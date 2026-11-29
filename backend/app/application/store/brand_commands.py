"""店舗の屋号割当更新系（Command）のユースケース実装。"""

from datetime import date, timedelta, timezone

from app.application.foundation.ports import Clock, IdGenerator
from app.application.store.brand_mappers import to_store_brand_item
from app.application.store.contracts import (
    CorporationStoreBrandItem,
    EndStoreBrandInput,
    RegisterStoreBrandInput,
    StoreBrandAssignmentItem,
    SwitchStoreBrandInput,
)
from app.application.store.mappers import (
    effective_date_not_future,
    next_recorded_at,
    store_audit_metadata,
    to_application_error,
)
from app.application.store.ports import (
    StoreBrandUnitOfWork,
    StoreBrandUnitOfWorkFactory,
    StoreUnitOfWork,
)
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainConflictError, DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.exceptions import (
    InvalidStoreUpdateError,
    StoreBrandAssignmentNotFoundError,
    StoreNotFoundError,
    StoreOperatorCorporationNotFoundError,
)
from app.domain.store.history import StoreBrandAssignment
from app.domain.store.identifiers import StoreId
from app.domain.store.primitives import StoreBrandName
from app.domain.store.services import validate_store_brand_no_overlap

_JAPAN_TIME = timezone(timedelta(hours=9))


def require_corporation_brand(
    uow: StoreUnitOfWork, brand_id: str, corporation_id: CorporationId
) -> CorporationStoreBrandItem:
    """法人が管理する屋号であることを確認する。"""
    brand = uow.brand_catalog.get(brand_id)
    if brand is None or brand.corporation_id != corporation_id.value:
        raise InvalidStoreUpdateError(
            "この開設者が管理している屋号を選んでください。", details={"field": "brand_id"}
        )
    return brand


def _assignment_brand_name(
    uow: StoreBrandUnitOfWork,
    corporation_id: CorporationId,
    brand_id: str | None,
    legacy_name: str | None,
) -> StoreBrandName:
    if brand_id is None:
        return StoreBrandName.parse(legacy_name or "")
    return StoreBrandName(require_corporation_brand(uow, brand_id, corporation_id).name)


def _require_store_active_at(
    uow: StoreBrandUnitOfWork, store_id: StoreId, target_date: date, *, field: str
) -> CorporationId:
    if uow.stores.get(store_id) is None:
        raise StoreNotFoundError(store_id.value)
    store = uow.stores.get_at(store_id, target_date)
    if store is None:
        raise InvalidStoreUpdateError(
            "店舗の登録開始日より前の日付は指定できません。",
            details={"field": field},
        )
    return store.corporation_id


class StoreBrandCommandService:
    """店舗屋号の登録・切替・終了を担う Command サービス。"""

    def __init__(
        self,
        *,
        uow_factory: StoreBrandUnitOfWorkFactory,
        clock: Clock,
        id_generator: IdGenerator,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._id_generator = id_generator

    def register_corporation_brand(
        self, corporation_id: str, name: str
    ) -> CorporationStoreBrandItem:
        """法人が店舗で使用する屋号を登録する。"""
        try:
            target = CorporationId.parse(corporation_id)
            brand = CorporationStoreBrandItem(
                self._id_generator.new_id(), target.value, StoreBrandName.parse(name).value
            )
            with self._uow_factory() as uow:
                if uow.corporation_lookup.get_status(target.value) is None:
                    raise StoreOperatorCorporationNotFoundError(target.value)
                uow.brand_catalog.add(brand)
                uow.commit()
            return brand
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def register_brand(
        self, store_id: str, data: RegisterStoreBrandInput
    ) -> StoreBrandAssignmentItem:
        """店舗に屋号適用期間を登録する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            target_store_id = StoreId(store_id)
            valid_from = effective_date_not_future(data.valid_from, today, field="valid_from")
            period = EffectiveDateRange(valid_from, data.valid_to)
            audit = store_audit_metadata(data.evidence, data.recorded_by)
            with self._uow_factory() as uow:
                corporation_id = _require_store_active_at(
                    uow, target_store_id, valid_from, field="valid_from"
                )
                assignment = StoreBrandAssignment(
                    id=self._id_generator.new_id(),
                    store_id=target_store_id,
                    brand_name=_assignment_brand_name(
                        uow, corporation_id, data.brand_id, data.brand_name
                    ),
                    period=period,
                    recorded_at=AwareDatetime(now_raw),
                    catalog_brand_id=data.brand_id,
                )
                existing = uow.brands.list_by_store(target_store_id)
                validate_store_brand_no_overlap(assignment, existing)
                uow.set_audit(audit)
                uow.brands.add(assignment)
                if data.brand_id is not None:
                    uow.brand_catalog.link(assignment.id, data.brand_id)
                uow.commit()
            return to_store_brand_item(assignment, audit=audit)
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def switch_brand(self, store_id: str, data: SwitchStoreBrandInput) -> StoreBrandAssignmentItem:
        """切替日 D で現行屋号を終了し、新しい屋号を開始する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            target_store_id = StoreId(store_id)
            eff_date = effective_date_not_future(data.effective_date, today, field="effective_date")
            audit = store_audit_metadata(data.evidence, data.recorded_by)
            with self._uow_factory() as uow:
                corporation_id = _require_store_active_at(
                    uow, target_store_id, eff_date, field="effective_date"
                )
                new_brand_name = _assignment_brand_name(
                    uow, corporation_id, data.brand_id, data.brand_name
                )
                existing = uow.brands.list_by_store(target_store_id)
                current = next(
                    (b for b in existing if b.period.contains(eff_date)),
                    None,
                )
                if current is None:
                    raise InvalidStoreUpdateError(
                        "切替元となる有効な屋号が登録されていません。",
                        details={"field": "effective_date"},
                    )
                same_brand = (
                    data.brand_id == uow.brand_catalog.linked_brand_id(current.id)
                    if data.brand_id is not None
                    else new_brand_name == current.brand_name
                )
                if same_brand:
                    raise InvalidStoreUpdateError(
                        "現在と同じ屋号へは切り替えできません。",
                        details={"field": "brand_name"},
                    )
                recorded_at = next_recorded_at(AwareDatetime(now_raw), current.recorded_at)
                closed_old = current.end(end_date=eff_date, recorded_at=recorded_at)
                new_assignment = StoreBrandAssignment(
                    id=self._id_generator.new_id(),
                    store_id=target_store_id,
                    brand_name=new_brand_name,
                    period=EffectiveDateRange(eff_date, None),
                    recorded_at=recorded_at,
                    catalog_brand_id=data.brand_id,
                )
                others = [closed_old, *(b for b in existing if b.id != current.id)]
                validate_store_brand_no_overlap(new_assignment, others)
                uow.set_audit(audit)
                uow.brands.save(closed_old)
                uow.brands.add(new_assignment)
                if data.brand_id is not None:
                    uow.brand_catalog.link(new_assignment.id, data.brand_id)
                uow.commit()
            return to_store_brand_item(new_assignment, audit=audit)
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def end_brand(
        self, store_id: str, assignment_id: str | date, data: EndStoreBrandInput
    ) -> StoreBrandAssignmentItem:
        """指定日で屋号の適用期間を終了する。"""
        now_raw = self._clock.now()
        try:
            target_store_id = StoreId(store_id)
            audit = store_audit_metadata(data.evidence, data.recorded_by)
            with self._uow_factory() as uow:
                if uow.stores.get(target_store_id) is None:
                    raise StoreNotFoundError(store_id)
                if isinstance(assignment_id, date):
                    matches = [
                        item
                        for item in uow.brands.list_by_store(target_store_id)
                        if item.period.valid_from == assignment_id
                    ]
                    if len(matches) > 1:
                        raise DomainConflictError("適用開始日から更新対象を一意に特定できません。")
                    current = matches[0] if matches else None
                else:
                    current = uow.brands.get(target_store_id, assignment_id)
                if current is None:
                    raise StoreBrandAssignmentNotFoundError(str(assignment_id))
                recorded_at = next_recorded_at(AwareDatetime(now_raw), current.recorded_at)
                ended = current.end(end_date=data.valid_to, recorded_at=recorded_at)
                uow.set_audit(audit)
                uow.brands.save(ended)
                uow.commit()
            return to_store_brand_item(ended, audit=audit)
        except DomainError as exc:
            raise to_application_error(exc) from exc
