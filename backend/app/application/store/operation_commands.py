"""店舗運用情報の改訂記録ユースケース。"""

from datetime import date

from app.application.foundation.ports import Clock
from app.application.store.contracts import StoreOperationInput, StoreOperationRevisionInfo
from app.application.store.mappers import (
    next_recorded_at,
    store_audit_metadata,
    to_application_error,
)
from app.application.store.operation_mappers import to_domain_operation, to_revision_info
from app.application.store.operation_ports import (
    AuditedStoreOperation,
    StoreOperationUnitOfWorkFactory,
)
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.exceptions import InvalidStoreUpdateError, StoreNotFoundError
from app.domain.store.identifiers import StoreId
from app.domain.store.operations import JAPAN_TIME, StoreOperationRevision


class StoreOperationCommandService:
    """連絡先・営業日時・掲示確認の改訂をそれぞれ追記する。"""

    def __init__(self, uow_factory: StoreOperationUnitOfWorkFactory, clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def record_operation(
        self,
        store_id: str,
        data: StoreOperationInput,
        *,
        valid_from: date | None,
        evidence: str | None,
        recorded_by: str,
    ) -> StoreOperationRevisionInfo:
        """対象項目の全体を指定日付から有効にする改訂を記録する。"""
        try:
            target = StoreId(store_id)
            values = to_domain_operation(data)
            audit = store_audit_metadata(evidence, recorded_by)
            with self._uow_factory() as uow:
                now = AwareDatetime(self._clock.now())
                effective = valid_from or now.value.astimezone(JAPAN_TIME).date()
                store = uow.stores.get_at(target, effective)
                if store is None:
                    if uow.stores.get(target) is None:
                        raise StoreNotFoundError(store_id)
                    raise InvalidStoreUpdateError(
                        "店舗の登録開始日より前の日付は指定できません。",
                        details={"field": "valid_from"},
                    )
                previous = uow.operations.latest_recorded_at(target) or store.created_at
                recorded_at = next_recorded_at(now, previous)
                operation: AuditedStoreOperation = (
                    StoreOperationRevision(effective, recorded_at, values),
                    audit,
                )
                uow.operations.add(target, operation)
                uow.commit()
        except DomainError as exc:
            raise to_application_error(exc) from exc
        return to_revision_info(operation)
