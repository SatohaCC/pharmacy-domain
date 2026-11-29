"""店舗更新系（Command）のユースケース実装。"""

from datetime import UTC, date, timedelta, timezone

from app.application.foundation.audit import AuditMetadata, normalize_evidence
from app.application.foundation.ports import Clock, IdGenerator
from app.application.store.brand_commands import require_corporation_brand
from app.application.store.contracts import (
    ChangeStoreBusinessStatusInput,
    ChangeStoreSystemInputStatusInput,
    RegisterStoreInput,
    RenameStoreInput,
    StoreItem,
    TransferStoreCorporationInput,
    UpdateStoreSettingsInput,
)
from app.application.store.mappers import (
    parse_business_status,
    parse_system_input_status,
    to_application_error,
    to_store_item,
)
from app.application.store.ports import StoreUnitOfWork, StoreUnitOfWorkFactory
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import PharmacyStore, StoreBrandAssignment
from app.domain.store.exceptions import (
    InvalidOperatorCorporationStatusError,
    InvalidStoreUpdateError,
    StoreNotFoundError,
    StoreOperatorCorporationNotFoundError,
)
from app.domain.store.identifiers import StoreBrandAssignmentId, StoreId
from app.domain.store.primitives import StoreBrandName, StoreName
from app.domain.store.value_objects import StoreBusinessStatus, StoreChangeKind, StoreUpdateEvent

_JAPAN_TIME = timezone(timedelta(hours=9))


def _effective_date(requested: date | None, today: date, *, field: str = "effective_date") -> date:
    if requested is None:
        return today
    if requested > today:
        raise DomainValidationError(
            "将来の効力日は指定できません。",
            details={"field": field},
        )
    return requested


def _audit_metadata(evidence: str | None, recorded_by: str | None) -> AuditMetadata:
    return AuditMetadata(
        evidence=normalize_evidence(evidence, max_length=500, allow_multiline=False),
        recorded_by=recorded_by,
    )


def _next_recorded_at(clock_time: AwareDatetime, previous: AwareDatetime) -> AwareDatetime:
    prev_utc = previous.value.astimezone(UTC)
    actual_utc = clock_time.value.astimezone(UTC)
    return AwareDatetime(
        actual_utc if actual_utc > prev_utc else prev_utc + timedelta(microseconds=1)
    )


def _require_operator_corporation(
    uow: StoreUnitOfWork,
    corporation_id: CorporationId,
    *,
    require_active: bool,
) -> None:
    status = uow.corporation_lookup.get_status(corporation_id.value)
    if status is None:
        raise StoreOperatorCorporationNotFoundError(corporation_id.value)
    if require_active and status != "active":
        raise InvalidOperatorCorporationStatusError(
            "新規開設または切替先の所属法人は存続状態（active）である必要があります。",
            details={"corporation_id": corporation_id.value, "status": status},
        )


def _require_store_at(
    uow: StoreUnitOfWork, store_id: StoreId, effective_date: date
) -> PharmacyStore:
    store = uow.stores.get_at(store_id, effective_date)
    if store is None:
        raise InvalidStoreUpdateError(
            "店舗の登録開始日より前の効力日は指定できません。",
            details={"field": "effective_date"},
        )
    return store


class StoreCommandService:
    """店舗の登録・変更・所属法人切替を担う Command サービス。"""

    def __init__(
        self,
        *,
        uow_factory: StoreUnitOfWorkFactory,
        clock: Clock,
        id_generator: IdGenerator,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._id_generator = id_generator

    def register_store(self, data: RegisterStoreInput) -> StoreItem:
        """店舗を新規開設または過去店舗として登録し、初期所属法人を記録する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            now = AwareDatetime(now_raw)
            store_id = StoreId(self._id_generator.new_id())
            name = StoreName.parse(data.name)
            corporation_id = CorporationId.parse(data.corporation_id)
            business_status = parse_business_status(data.business_status)
            system_input_status = parse_system_input_status(data.system_input_status)
            effective_from = _effective_date(data.effective_from, today, field="effective_from")
            audit = _audit_metadata(data.evidence, data.recorded_by)
            store = PharmacyStore(
                id=store_id,
                name=name,
                corporation_id=corporation_id,
                business_status=business_status,
                system_input_status=system_input_status,
                created_at=now,
                updated_at=now,
            )
            event = store.register(effective_from=effective_from)
            with self._uow_factory() as uow:
                _require_operator_corporation(
                    uow,
                    corporation_id,
                    require_active=(business_status == StoreBusinessStatus.PREPARING),
                )
                brand = (
                    require_corporation_brand(uow, data.brand_id, corporation_id)
                    if data.brand_id is not None
                    else None
                )
                uow.set_audit(audit)
                snapshot = uow.stores.add(store.id, event)
                if brand is not None:
                    assignment = StoreBrandAssignment(
                        StoreBrandAssignmentId(self._id_generator.new_id()),
                        store.id,
                        StoreBrandName(brand.name),
                        EffectiveDateRange(effective_from),
                        now,
                        catalog_brand_id=brand.id,
                    )
                    uow.brands.add(assignment)
                    uow.brand_catalog.link(assignment.id.value, brand.id)
                uow.commit()
            return to_store_item(snapshot)
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def rename_store(self, store_id: str, data: RenameStoreInput) -> StoreItem:
        """店舗名を変更し、変更イベントを集約へ追記する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            target_id = StoreId(store_id)
            new_name = StoreName.parse(data.name)
            effective_date = _effective_date(data.effective_date, today)
            audit = _audit_metadata(data.evidence, data.recorded_by)
            with self._uow_factory() as uow:
                store = uow.stores.get(target_id)
                if store is None:
                    raise StoreNotFoundError(store_id)
                recorded_at = _next_recorded_at(AwareDatetime(now_raw), store.updated_at)
                effective_store = _require_store_at(uow, target_id, effective_date)
                event = effective_store.rename(
                    new_name,
                    effective_date=effective_date,
                    recorded_at=recorded_at,
                )
                uow.set_audit(audit)
                snapshot = uow.stores.save(target_id, event, as_of_today=today)
                uow.commit()
            return to_store_item(snapshot)
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def update_settings(self, store_id: str, data: UpdateStoreSettingsInput) -> StoreItem:
        """店舗名と状態の変更を同じ取引で確定する。"""
        now = AwareDatetime(self._clock.now())
        today = now.value.astimezone(_JAPAN_TIME).date()
        try:
            target = StoreId(store_id)
            with self._uow_factory() as uow:
                store = uow.stores.get(target)
                if store is None:
                    raise StoreNotFoundError(store_id)
                effective_store = _require_store_at(uow, target, today)
                recorded = _next_recorded_at(now, store.updated_at)
                events: list[StoreUpdateEvent] = []
                if data.name is not None:
                    events.append(
                        effective_store.rename(
                            StoreName.parse(data.name), effective_date=today, recorded_at=recorded
                        )
                    )
                    recorded = _next_recorded_at(now, recorded)
                if data.business_status is not None:
                    events.append(
                        effective_store.change_business_status(
                            parse_business_status(data.business_status),
                            effective_date=today,
                            recorded_at=recorded,
                            latest_status_date=uow.stores.latest_effective_date(
                                target, StoreChangeKind.STATUS_CHANGE
                            ),
                        )
                    )
                    recorded = _next_recorded_at(now, recorded)
                if data.system_input_status is not None:
                    events.append(
                        effective_store.change_system_input_status(
                            parse_system_input_status(data.system_input_status),
                            effective_date=today,
                            recorded_at=recorded,
                        )
                    )
                if not events:
                    raise InvalidStoreUpdateError("変更する店舗設定を指定してください。")
                uow.set_audit(_audit_metadata(None, data.recorded_by))
                snapshot = uow.stores.save(target, events[0], as_of_today=today)
                for event in events[1:]:
                    snapshot = uow.stores.save(target, event, as_of_today=today)
                uow.commit()
            return to_store_item(snapshot)
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def change_business_status(
        self, store_id: str, data: ChangeStoreBusinessStatusInput
    ) -> StoreItem:
        """店舗の営業状態を変更し、変更イベントを集約へ追記する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            target_id = StoreId(store_id)
            target_status = parse_business_status(data.business_status)
            effective_date = _effective_date(data.effective_date, today)
            audit = _audit_metadata(data.evidence, data.recorded_by)
            with self._uow_factory() as uow:
                store = uow.stores.get(target_id)
                if store is None:
                    raise StoreNotFoundError(store_id)
                recorded_at = _next_recorded_at(AwareDatetime(now_raw), store.updated_at)
                effective_store = _require_store_at(uow, target_id, effective_date)
                event = effective_store.change_business_status(
                    target_status,
                    effective_date=effective_date,
                    recorded_at=recorded_at,
                    latest_status_date=uow.stores.latest_effective_date(
                        target_id, StoreChangeKind.STATUS_CHANGE
                    ),
                )
                uow.set_audit(audit)
                snapshot = uow.stores.save(target_id, event, as_of_today=today)
                uow.commit()
            return to_store_item(snapshot)
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def change_system_input_status(
        self, store_id: str, data: ChangeStoreSystemInputStatusInput
    ) -> StoreItem:
        """店舗のシステム入力状態を変更し、変更イベントを集約へ追記する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            target_id = StoreId(store_id)
            target_status = parse_system_input_status(data.system_input_status)
            effective_date = _effective_date(data.effective_date, today)
            audit = _audit_metadata(data.evidence, data.recorded_by)
            with self._uow_factory() as uow:
                store = uow.stores.get(target_id)
                if store is None:
                    raise StoreNotFoundError(store_id)
                recorded_at = _next_recorded_at(AwareDatetime(now_raw), store.updated_at)
                effective_store = _require_store_at(uow, target_id, effective_date)
                event = effective_store.change_system_input_status(
                    target_status,
                    effective_date=effective_date,
                    recorded_at=recorded_at,
                )
                uow.set_audit(audit)
                snapshot = uow.stores.save(target_id, event, as_of_today=today)
                uow.commit()
            return to_store_item(snapshot)
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def transfer_corporation(self, store_id: str, data: TransferStoreCorporationInput) -> StoreItem:
        """切替日 D で所属法人（開設者）を切り替えるイベントを集約へ追記する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            target_id = StoreId(store_id)
            new_corporation_id = CorporationId.parse(data.corporation_id)
            effective_date = _effective_date(data.effective_date, today)
            audit = _audit_metadata(data.evidence, data.recorded_by)
            with self._uow_factory() as uow:
                store = uow.stores.get(target_id)
                if store is None:
                    raise StoreNotFoundError(store_id)
                _require_operator_corporation(uow, new_corporation_id, require_active=True)
                recorded_at = _next_recorded_at(AwareDatetime(now_raw), store.updated_at)
                effective_store = _require_store_at(uow, target_id, effective_date)
                event = effective_store.transfer_corporation(
                    new_corporation_id,
                    effective_date=effective_date,
                    recorded_at=recorded_at,
                    latest_transfer_date=uow.stores.latest_effective_date(
                        target_id, StoreChangeKind.CORPORATION_CHANGE
                    ),
                )
                uow.set_audit(audit)
                snapshot = uow.stores.save(target_id, event, as_of_today=today)
                uow.commit()
            return to_store_item(snapshot)
        except DomainError as exc:
            raise to_application_error(exc) from exc
