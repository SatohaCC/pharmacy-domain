"""店舗の物理拠点（移転履歴）更新系（Command）のユースケース実装。"""

from datetime import date, timedelta, timezone

from app.application.foundation.ports import Clock, IdGenerator
from app.application.store.contracts import (
    RegisterStoreLocationInput,
    RelocateStoreLocationInput,
    StoreLocationItem,
    UpdateStoreLocationInput,
)
from app.application.store.location_mappers import to_store_location_item
from app.application.store.mappers import (
    effective_date_not_future,
    next_recorded_at,
    store_audit_metadata,
    to_application_error,
)
from app.application.store.ports import StoreLocationUnitOfWork, StoreLocationUnitOfWorkFactory
from app.domain.foundation.exceptions import DomainConflictError, DomainError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import StoreLocation
from app.domain.store.exceptions import (
    InvalidStoreUpdateError,
    StoreLocationNotFoundError,
    StoreNotFoundError,
)
from app.domain.store.identifiers import StoreId
from app.domain.store.primitives import StoreAddress, StoreBuildingSection
from app.domain.store.services import validate_store_location_no_overlap
from app.domain.store.value_objects import GeoCoordinates, StoreLocationCompliance

_JAPAN_TIME = timezone(timedelta(hours=9))
_REQUIRED_UPDATE_FIELDS = frozenset(
    {
        "address",
        "has_privacy_counter",
        "is_smoke_free_premises",
        "is_independent_from_medical_institution",
    }
)


def _require_store_active_at(
    uow: StoreLocationUnitOfWork, store_id: StoreId, target_date: date, *, field: str
) -> None:
    if uow.stores.get(store_id) is None:
        raise StoreNotFoundError(store_id.value)
    if uow.stores.get_at(store_id, target_date) is None:
        raise InvalidStoreUpdateError(
            "店舗の登録開始日より前の日付は指定できません。",
            details={"field": field},
        )


def _build_location(
    *,
    location_id: str,
    store_id: StoreId,
    address_raw: str,
    section_raw: str | None,
    latitude: float | None,
    longitude: float | None,
    has_privacy_counter: bool,
    is_smoke_free_premises: bool,
    is_independent_from_medical_institution: bool,
    period: EffectiveDateRange,
    recorded_at: AwareDatetime,
) -> StoreLocation:
    address = StoreAddress.parse(address_raw)
    section = StoreBuildingSection.parse(section_raw) if section_raw is not None else None
    coordinates = GeoCoordinates.from_optional(latitude, longitude)
    compliance = StoreLocationCompliance(
        has_privacy_counter=has_privacy_counter,
        is_smoke_free_premises=is_smoke_free_premises,
        is_independent_from_medical_institution=is_independent_from_medical_institution,
    )
    return StoreLocation(
        id=location_id,
        store_id=store_id,
        address=address,
        section=section,
        coordinates=coordinates,
        compliance=compliance,
        period=period,
        recorded_at=recorded_at,
    )


class StoreLocationCommandService:
    """店舗の物理拠点登録・移転・属性更新を担う Command サービス。"""

    def __init__(
        self,
        *,
        uow_factory: StoreLocationUnitOfWorkFactory,
        clock: Clock,
        id_generator: IdGenerator,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._id_generator = id_generator

    def register_location(
        self, store_id: str, data: RegisterStoreLocationInput
    ) -> StoreLocationItem:
        """店舗に物理拠点を登録し、初回改訂を保存する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            target_store_id = StoreId(store_id)
            valid_from = effective_date_not_future(data.valid_from, today, field="valid_from")
            period = EffectiveDateRange(valid_from, data.valid_to)
            audit = store_audit_metadata(data.evidence, data.recorded_by)
            new_location = _build_location(
                location_id=self._id_generator.new_id(),
                store_id=target_store_id,
                address_raw=data.address,
                section_raw=data.section,
                latitude=data.latitude,
                longitude=data.longitude,
                has_privacy_counter=data.has_privacy_counter,
                is_smoke_free_premises=data.is_smoke_free_premises,
                is_independent_from_medical_institution=(
                    data.is_independent_from_medical_institution
                ),
                period=period,
                recorded_at=AwareDatetime(now_raw),
            )
            with self._uow_factory() as uow:
                _require_store_active_at(uow, target_store_id, valid_from, field="valid_from")
                existing = uow.locations.list_by_store(target_store_id)
                validate_store_location_no_overlap(new_location, existing)
                uow.set_audit(audit)
                uow.locations.add(new_location)
                uow.commit()
            return to_store_location_item(new_location, audit=audit)
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def relocate_location(
        self, store_id: str, data: RelocateStoreLocationInput
    ) -> StoreLocationItem:
        """切替日 D で現在の物理拠点を閉じ、新しい物理拠点を開始する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            target_store_id = StoreId(store_id)
            eff_date = effective_date_not_future(data.effective_date, today, field="effective_date")
            audit = store_audit_metadata(data.evidence, data.recorded_by)
            with self._uow_factory() as uow:
                _require_store_active_at(uow, target_store_id, eff_date, field="effective_date")
                existing = uow.locations.list_by_store(target_store_id)
                current = next(
                    (loc for loc in existing if loc.period.contains(eff_date)),
                    None,
                )
                if current is None:
                    raise InvalidStoreUpdateError(
                        "移転元となる有効な物理拠点が登録されていません。",
                        details={"field": "effective_date"},
                    )
                recorded_at = next_recorded_at(AwareDatetime(now_raw), current.recorded_at)
                closed_old = current.close_at(eff_date, recorded_at=recorded_at)
                new_location = _build_location(
                    location_id=self._id_generator.new_id(),
                    store_id=target_store_id,
                    address_raw=data.address,
                    section_raw=data.section,
                    latitude=data.latitude,
                    longitude=data.longitude,
                    has_privacy_counter=data.has_privacy_counter,
                    is_smoke_free_premises=data.is_smoke_free_premises,
                    is_independent_from_medical_institution=(
                        data.is_independent_from_medical_institution
                    ),
                    period=EffectiveDateRange(eff_date, None),
                    recorded_at=recorded_at,
                )
                others = [closed_old, *(loc for loc in existing if loc.id != current.id)]
                validate_store_location_no_overlap(new_location, others)
                uow.set_audit(audit)
                uow.locations.save(closed_old)
                uow.locations.add(new_location)
                uow.commit()
            return to_store_location_item(new_location, audit=audit)
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def update_location(
        self, store_id: str, location_id: str | date, data: UpdateStoreLocationInput
    ) -> StoreLocationItem:
        """物理拠点の所在地詳細・設備・禁煙・独立性確認フラグを更新する。"""
        now_raw = self._clock.now()
        try:
            target_store_id = StoreId(store_id)
            values: dict[str, object] = {
                "address": data.address,
                "section": data.section,
                "latitude": data.latitude,
                "longitude": data.longitude,
                "has_privacy_counter": data.has_privacy_counter,
                "is_smoke_free_premises": data.is_smoke_free_premises,
                "is_independent_from_medical_institution": (
                    data.is_independent_from_medical_institution
                ),
            }
            fields = (
                data.provided_fields
                if data.provided_fields is not None
                else frozenset(k for k, v in values.items() if v is not None)
            )
            updatable_fields = fields - {"evidence"}
            if not updatable_fields:
                raise InvalidStoreUpdateError("更新する項目を指定してください。")
            for required_field in updatable_fields & _REQUIRED_UPDATE_FIELDS:
                if values.get(required_field) is None:
                    raise DomainValidationError(
                        "必須項目に null は指定できません。",
                        details={"field": required_field},
                    )
            audit = store_audit_metadata(data.evidence, data.recorded_by)
            with self._uow_factory() as uow:
                if uow.stores.get(target_store_id) is None:
                    raise StoreNotFoundError(store_id)
                if isinstance(location_id, date):
                    matches = [
                        item
                        for item in uow.locations.list_by_store(target_store_id)
                        if item.period.valid_from == location_id
                    ]
                    if len(matches) > 1:
                        raise DomainConflictError("適用開始日から更新対象を一意に特定できません。")
                    current = matches[0] if matches else None
                else:
                    current = uow.locations.get(target_store_id, location_id)
                if current is None:
                    raise StoreLocationNotFoundError(str(location_id))

                next_address = (
                    StoreAddress.parse(data.address)
                    if "address" in fields and data.address is not None
                    else current.address
                )
                next_section = (
                    (StoreBuildingSection.parse(data.section) if data.section is not None else None)
                    if "section" in fields
                    else current.section
                )
                if "latitude" in fields or "longitude" in fields:
                    cur_lat = (
                        current.coordinates.latitude.value
                        if current.coordinates is not None
                        else None
                    )
                    cur_lon = (
                        current.coordinates.longitude.value
                        if current.coordinates is not None
                        else None
                    )
                    next_lat = data.latitude if "latitude" in fields else cur_lat
                    next_lon = data.longitude if "longitude" in fields else cur_lon
                    next_coordinates = GeoCoordinates.from_optional(next_lat, next_lon)
                else:
                    next_coordinates = current.coordinates

                next_compliance = StoreLocationCompliance(
                    has_privacy_counter=(
                        data.has_privacy_counter
                        if "has_privacy_counter" in fields and data.has_privacy_counter is not None
                        else current.compliance.has_privacy_counter
                    ),
                    is_smoke_free_premises=(
                        data.is_smoke_free_premises
                        if "is_smoke_free_premises" in fields
                        and data.is_smoke_free_premises is not None
                        else current.compliance.is_smoke_free_premises
                    ),
                    is_independent_from_medical_institution=(
                        data.is_independent_from_medical_institution
                        if "is_independent_from_medical_institution" in fields
                        and data.is_independent_from_medical_institution is not None
                        else current.compliance.is_independent_from_medical_institution
                    ),
                )
                recorded_at = next_recorded_at(AwareDatetime(now_raw), current.recorded_at)
                updated = current.update(
                    address=next_address,
                    section=next_section,
                    coordinates=next_coordinates,
                    compliance=next_compliance,
                    recorded_at=recorded_at,
                )
                uow.set_audit(audit)
                uow.locations.save(updated)
                uow.commit()
            return to_store_location_item(updated, audit=audit)
        except DomainError as exc:
            raise to_application_error(exc) from exc
