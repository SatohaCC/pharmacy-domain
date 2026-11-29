"""店舗運用情報の書き込みと参照の外部ポート。"""

from datetime import date
from types import TracebackType
from typing import Protocol

from app.application.foundation.audit import AuditMetadata
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.history import (
    StoreOperationData,
    StoreOperationRevision,
)
from app.domain.store.identifiers import StoreId
from app.domain.store.repositories import StoreRepository

type AuditedStoreOperation = tuple[StoreOperationRevision[StoreOperationData], AuditMetadata]


class StoreOperationRepository(Protocol):
    """店舗運用情報の改訂を保持する。"""

    def latest_recorded_at(self, store_id: StoreId) -> AwareDatetime | None: ...

    def add(self, store_id: StoreId, operation: AuditedStoreOperation) -> None: ...


class StoreOperationUnitOfWork(Protocol):
    """店舗の登録と運用情報を書き込み時に同じトランザクションで扱う。"""

    @property
    def stores(self) -> StoreRepository: ...

    @property
    def operations(self) -> StoreOperationRepository: ...

    def commit(self) -> None: ...

    def __enter__(self) -> StoreOperationUnitOfWork: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...


class StoreOperationUnitOfWorkFactory(Protocol):
    """店舗運用情報用の Unit of Work を生成する。"""

    def __call__(self) -> StoreOperationUnitOfWork: ...


class StoreOperationQueryGateway(Protocol):
    """指定日・記録時点で有効な店舗運用情報を取得する。"""

    def get_effective(
        self, store_id: StoreId, *, as_of: date, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedStoreOperation, ...] | None: ...
