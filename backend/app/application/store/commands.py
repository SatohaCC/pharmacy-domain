"""店舗更新系（Command）のユースケース実装。"""

from datetime import UTC, date, timedelta, timezone

from app.application.foundation.ports import Clock, IdGenerator
from app.application.store.contracts import (
    ChangeStoreBusinessStatusInput,
    ChangeStoreSystemInputStatusInput,
    RegisterStoreInput,
    RenameStoreInput,
    StoreItem,
    StoreOperatorAssignmentItem,
    TransferStoreOperatorInput,
)
from app.application.store.mappers import (
    parse_business_status,
    parse_system_input_status,
    to_application_error,
    to_operator_assignment_item,
    to_store_item,
)
from app.application.store.ports import StoreUnitOfWork, StoreUnitOfWorkFactory
from app.domain.foundation.exceptions import DomainError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import PharmacyStore, StoreOperatorAssignment
from app.domain.store.exceptions import (
    InvalidOperatorCorporationStatusError,
    InvalidStoreUpdateError,
    StoreNotFoundError,
    StoreOperatorCorporationNotFoundError,
)
from app.domain.store.history import StoreHistory
from app.domain.store.identifiers import (
    OperatorCorporationId,
    StoreId,
    StoreOperatorAssignmentId,
)
from app.domain.store.primitives import StoreEvidence, StoreName
from app.domain.store.services import plan_operator_transfer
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


def _evidence(value: str | None) -> StoreEvidence | None:
    return StoreEvidence.parse(value) if value is not None else None


def _next_recorded_time(clock_time: AwareDatetime, current: PharmacyStore) -> AwareDatetime:
    previous = current.updated_at.value.astimezone(UTC)
    actual = clock_time.value.astimezone(UTC)
    return AwareDatetime(actual if actual > previous else previous + timedelta(microseconds=1))


def _require_operator_corporation(
    uow: StoreUnitOfWork,
    corporation_id: OperatorCorporationId,
    *,
    require_active: bool,
) -> None:
    status = uow.corporation_lookup.get_status(corporation_id.value)
    if status is None:
        raise StoreOperatorCorporationNotFoundError(corporation_id.value)
    if require_active and status != "active":
        raise InvalidOperatorCorporationStatusError(
            "新規開設または開設者切替先の法人は存続状態（active）である必要があります。",
            details={"corporation_id": corporation_id.value, "status": status},
        )


class StoreCommandService:
    """店舗の登録・変更・開設者切替を担う Command サービス。"""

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
        """店舗を新規開設または過去店舗として登録し、初期開設者関係を記録する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            now = AwareDatetime(now_raw)
            store_id = StoreId(self._id_generator.new_id())
            assignment_id = StoreOperatorAssignmentId(self._id_generator.new_id())
            name = StoreName.parse(data.name)
            operator_id = OperatorCorporationId(data.operator_corporation_id)
            business_status = parse_business_status(data.business_status)
            system_input_status = parse_system_input_status(data.system_input_status)
            effective_from = _effective_date(data.effective_from, today, field="effective_from")
            evidence = _evidence(data.evidence)
            store = PharmacyStore.create(
                id=store_id,
                name=name,
                business_status=business_status,
                system_input_status=system_input_status,
                created_at=now,
            )
            history = StoreHistory(()).record_registration(
                store,
                effective_from=effective_from,
                evidence=evidence,
                recorded_by=data.recorded_by,
            )
            assignment = StoreOperatorAssignment(
                id=assignment_id,
                store_id=store_id,
                operator_corporation_id=operator_id,
                period=EffectiveDateRange(effective_from, None),
                evidence=evidence,
                recorded_at=now,
                recorded_by=data.recorded_by,
            )
            require_active = business_status == StoreBusinessStatus.PREPARING
            with self._uow_factory() as uow:
                _require_operator_corporation(uow, operator_id, require_active=require_active)
                uow.stores.add(store, history.records[0])
                uow.operators.add(assignment)
                uow.commit()
            return to_store_item(
                store,
                current_operator_corporation_id=operator_id.value,
                valid_from=effective_from,
                valid_to=None,
            )
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def rename_store(self, store_id: str, data: RenameStoreInput) -> StoreItem:
        """店舗名を変更し、有効期間付き履歴を更新する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            target_id = StoreId(store_id)
            new_name = StoreName.parse(data.name)
            effective_date = _effective_date(data.effective_date, today)
            evidence = _evidence(data.evidence)
            with self._uow_factory() as uow:
                current = uow.stores.get(target_id)
                history = uow.stores.get_history(target_id)
                if current is None or history is None:
                    raise StoreNotFoundError(store_id)
                recorded_at = _next_recorded_time(AwareDatetime(now_raw), current)
                updated = current.rename(new_name, updated_at=recorded_at)
                updated_history = history.record_rename(
                    updated,
                    effective_date=effective_date,
                    evidence=evidence,
                    recorded_by=data.recorded_by,
                )
                uow.stores.save(updated, updated_history.records[-1])
                uow.stores.replace_history(target_id, updated_history)
                active_op = uow.operators.find_active_on(target_id, today)
                uow.commit()
            latest_period = updated_history.records[-1].period
            return to_store_item(
                updated,
                current_operator_corporation_id=(
                    active_op.operator_corporation_id.value if active_op is not None else None
                ),
                valid_from=latest_period.valid_from,
                valid_to=latest_period.valid_to,
            )
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def change_business_status(
        self, store_id: str, data: ChangeStoreBusinessStatusInput
    ) -> StoreItem:
        """店舗の営業状態を変更し、履歴を追記する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            target_id = StoreId(store_id)
            target_status = parse_business_status(data.business_status)
            effective_date = _effective_date(data.effective_date, today)
            evidence = _evidence(data.evidence)
            with self._uow_factory() as uow:
                current = uow.stores.get(target_id)
                history = uow.stores.get_history(target_id)
                if current is None or history is None:
                    raise StoreNotFoundError(store_id)
                recorded_at = _next_recorded_time(AwareDatetime(now_raw), current)
                updated = current.change_business_status(target_status, updated_at=recorded_at)
                updated_history = history.record_business_status_change(
                    updated,
                    effective_date=effective_date,
                    evidence=evidence,
                    recorded_by=data.recorded_by,
                )
                uow.stores.save(updated, updated_history.records[-1])
                uow.stores.replace_history(target_id, updated_history)
                active_op = uow.operators.find_active_on(target_id, today)
                uow.commit()
            latest_period = updated_history.records[-1].period
            return to_store_item(
                updated,
                current_operator_corporation_id=(
                    active_op.operator_corporation_id.value if active_op is not None else None
                ),
                valid_from=latest_period.valid_from,
                valid_to=latest_period.valid_to,
            )
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def change_system_input_status(
        self, store_id: str, data: ChangeStoreSystemInputStatusInput
    ) -> StoreItem:
        """店舗のシステム入力状態を変更する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            target_id = StoreId(store_id)
            target_status = parse_system_input_status(data.system_input_status)
            effective_date = _effective_date(data.effective_date, today)
            evidence = _evidence(data.evidence)
            with self._uow_factory() as uow:
                current = uow.stores.get(target_id)
                history = uow.stores.get_history(target_id)
                if current is None or history is None:
                    raise StoreNotFoundError(store_id)
                recorded_at = _next_recorded_time(AwareDatetime(now_raw), current)
                updated = current.change_system_input_status(target_status, updated_at=recorded_at)
                updated_history = history.record_system_input_status_change(
                    updated,
                    effective_date=effective_date,
                    evidence=evidence,
                    recorded_by=data.recorded_by,
                )
                uow.stores.save(updated, updated_history.records[-1])
                uow.stores.replace_history(target_id, updated_history)
                active_op = uow.operators.find_active_on(target_id, today)
                uow.commit()
            latest_period = updated_history.records[-1].period
            return to_store_item(
                updated,
                current_operator_corporation_id=(
                    active_op.operator_corporation_id.value if active_op is not None else None
                ),
                valid_from=latest_period.valid_from,
                valid_to=latest_period.valid_to,
            )
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def transfer_operator(
        self, store_id: str, data: TransferStoreOperatorInput
    ) -> StoreOperatorAssignmentItem:
        """切替日 D で現在の開設者関係を閉じ、新しい開設者法人を開始する。"""
        now_raw = self._clock.now()
        today = now_raw.astimezone(_JAPAN_TIME).date()
        try:
            target_id = StoreId(store_id)
            new_operator_id = OperatorCorporationId(data.operator_corporation_id)
            effective_date = _effective_date(data.effective_date, today)
            evidence = _evidence(data.evidence)
            new_assignment_id = StoreOperatorAssignmentId(self._id_generator.new_id())
            recorded_at = AwareDatetime(now_raw)
            with self._uow_factory() as uow:
                store = uow.stores.get(target_id)
                if store is None:
                    raise StoreNotFoundError(store_id)
                _require_operator_corporation(uow, new_operator_id, require_active=True)
                existing = uow.operators.list_by_store(target_id)
                current_assignment = uow.operators.find_active_on(target_id, effective_date)
                if current_assignment is None:
                    raise InvalidStoreUpdateError(
                        "指定された切替日に有効な開設者関係が存在しません。",
                        details={"effective_date": effective_date.isoformat()},
                    )
                closed_current, new_assignment = plan_operator_transfer(
                    existing=existing,
                    current=current_assignment,
                    new_assignment_id=new_assignment_id,
                    new_operator_corporation_id=new_operator_id,
                    effective_date=effective_date,
                    evidence=evidence,
                    recorded_at=recorded_at,
                    recorded_by=data.recorded_by,
                )
                uow.operators.update(closed_current)
                uow.operators.add(new_assignment)
                uow.commit()
            return to_operator_assignment_item(new_assignment)
        except DomainError as exc:
            raise to_application_error(exc) from exc
