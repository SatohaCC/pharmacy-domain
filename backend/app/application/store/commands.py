"""店舗更新系（Command）のユースケース実装。"""

from dataclasses import replace
from datetime import UTC, date, timedelta, timezone

from app.application.foundation.audit import AuditMetadata, normalize_evidence
from app.application.foundation.ports import Clock, IdGenerator
from app.application.store.contracts import (
    ChangeStoreBusinessStatusInput,
    ChangeStoreSystemInputStatusInput,
    RegisterStoreInput,
    RenameStoreInput,
    StoreItem,
    TransferStoreCorporationInput,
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
from app.domain.store.entities import PharmacyStore
from app.domain.store.exceptions import (
    InvalidOperatorCorporationStatusError,
    StoreNotFoundError,
    StoreOperatorCorporationNotFoundError,
)
from app.domain.store.identifiers import StoreId
from app.domain.store.primitives import StoreName
from app.domain.store.value_objects import StoreBusinessStatus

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
            store = PharmacyStore.register(
                id=store_id,
                name=name,
                corporation_id=corporation_id,
                business_status=business_status,
                system_input_status=system_input_status,
                effective_from=effective_from,
                recorded_at=now,
            )
            with self._uow_factory() as uow:
                _require_operator_corporation(
                    uow,
                    corporation_id,
                    require_active=(business_status == StoreBusinessStatus.PREPARING),
                )
                uow.set_audit(audit)
                uow.stores.add(store, as_of_today=today)
                uow.commit()
            return to_store_item(store.current_snapshot(today))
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
                updated = store.rename(
                    new_name,
                    effective_date=effective_date,
                    recorded_at=recorded_at,
                )
                uow.set_audit(audit)
                uow.stores.save(updated, as_of_today=today)
                uow.commit()
            return to_store_item(
                replace(updated.current_snapshot(today), updated_at=updated.updated_at)
            )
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
                updated = store.change_business_status(
                    target_status,
                    effective_date=effective_date,
                    recorded_at=recorded_at,
                )
                uow.set_audit(audit)
                uow.stores.save(updated, as_of_today=today)
                uow.commit()
            return to_store_item(
                replace(updated.current_snapshot(today), updated_at=updated.updated_at)
            )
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
                updated = store.change_system_input_status(
                    target_status,
                    effective_date=effective_date,
                    recorded_at=recorded_at,
                )
                uow.set_audit(audit)
                uow.stores.save(updated, as_of_today=today)
                uow.commit()
            return to_store_item(
                replace(updated.current_snapshot(today), updated_at=updated.updated_at)
            )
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
                updated = store.transfer_corporation(
                    new_corporation_id,
                    effective_date=effective_date,
                    recorded_at=recorded_at,
                )
                uow.set_audit(audit)
                uow.stores.save(updated, as_of_today=today)
                uow.commit()
            return to_store_item(
                replace(updated.current_snapshot(today), updated_at=updated.updated_at)
            )
        except DomainError as exc:
            raise to_application_error(exc) from exc
