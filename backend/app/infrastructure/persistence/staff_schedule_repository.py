"""店舗の営業時間参照・改訂の永続化。

staff コンテキストの Port（``StaffScheduleRepository``）の実装として、
公開契約型（``StoreScheduleData``）と store Domain 型の変換を担う。
"""

from datetime import date

from app.application.foundation.audit import AuditMetadata
from app.application.store.contracts import StoreScheduleData
from app.application.store.operation_mappers import to_domain_operation, to_schedule_data
from app.application.store.operation_ports import AuditedStoreOperation
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import StoreOperationRevision, StoreSchedule
from app.infrastructure.persistence.store_operation_repository import (
    SqlAlchemyStoreOperationRepository,
    load_effective_operations,
)


class SqlAlchemyStaffScheduleRepository(SqlAlchemyStoreOperationRepository):
    """店舗運用の営業時間改訂を同じ接続で扱う。"""

    def get_effective(self, store_id: StoreId, day: date) -> tuple[AuditedStoreOperation, ...]:
        """基準日時点で有効な店舗運用リビジョンを返す。"""
        return load_effective_operations(self._connection, store_id, as_of=day, recorded_as_of=None)

    def get_schedule(self, store_id: StoreId, day: date) -> StoreScheduleData | None:
        """基準日時点で有効な営業時間を公開契約型で返す。未登録なら None。"""
        for operation in self.get_effective(store_id, day):
            if isinstance(operation[0].data, StoreSchedule):
                return to_schedule_data(operation[0].data)
        return None

    def add_schedule(
        self,
        store_id: StoreId,
        effective: date,
        recorded_at: AwareDatetime,
        data: StoreScheduleData,
        audit: AuditMetadata,
    ) -> AuditedStoreOperation:
        """営業時間の公開契約を検証済みドメインモデルへ変換して改訂を追記する。"""
        revision = StoreOperationRevision(effective, recorded_at, to_domain_operation(data))
        operation: AuditedStoreOperation = (revision, audit)
        self.add(store_id, operation)
        return operation
