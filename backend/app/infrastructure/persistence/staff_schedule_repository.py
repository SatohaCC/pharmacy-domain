"""店舗の営業時間参照・改訂の永続化。"""

from datetime import date

from app.application.store.operation_ports import AuditedStoreOperation
from app.domain.store.identifiers import StoreId
from app.infrastructure.persistence.store_operation_repository import (
    SqlAlchemyStoreOperationRepository,
    load_effective_operations,
)


class SqlAlchemyStaffScheduleRepository(SqlAlchemyStoreOperationRepository):
    """店舗運用の営業時間改訂を同じ接続で扱う。"""

    def get_effective(self, store_id: StoreId, day: date) -> tuple[AuditedStoreOperation, ...]:
        """基準日時点で有効な店舗運用リビジョンを返す。"""
        return load_effective_operations(self._connection, store_id, as_of=day, recorded_as_of=None)
