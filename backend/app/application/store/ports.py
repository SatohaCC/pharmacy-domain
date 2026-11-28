"""店舗ユースケースが所有する Outbound Port 定義。"""

from datetime import date
from types import TracebackType
from typing import Protocol

from app.application.store.contracts import ListStoresQuery, StoreItem, StoreListResult
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import StoreOperatorAssignment
from app.domain.store.history import StoreHistoryRecord
from app.domain.store.identifiers import StoreId
from app.domain.store.repositories import (
    StoreOperatorAssignmentRepository,
    StoreRepository,
)


class OperatorCorporationLookup(Protocol):
    """開設者法人の存在と存続状態を照会する読み取り専用ポート。"""

    def get_status(self, corporation_id: str) -> str | None:
        """法人が存在すれば存続状態文字列（active/dissolved/merged_out）、なければ None。"""
        ...


class StoreUnitOfWork(Protocol):
    """店舗更新の原子性境界を表す Unit of Work 契約。"""

    @property
    def stores(self) -> StoreRepository:
        """同一トランザクション内の店舗リポジトリを返す。"""
        ...

    @property
    def operators(self) -> StoreOperatorAssignmentRepository:
        """同一トランザクション内の開設者関係リポジトリを返す。"""
        ...

    @property
    def corporation_lookup(self) -> OperatorCorporationLookup:
        """同一トランザクション内の開設者法人照会ポートを返す。"""
        ...

    def __enter__(self) -> StoreUnitOfWork:
        """トランザクションスコープを開始する。"""
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """未確定の変更を破棄して資源を解放する。"""
        ...

    def commit(self) -> None:
        """変更を確定する。"""
        ...

    def rollback(self) -> None:
        """変更を破棄する。"""
        ...


class StoreUnitOfWorkFactory(Protocol):
    """操作ごとに独立した StoreUnitOfWork を生成するファクトリ。"""

    def __call__(self) -> StoreUnitOfWork:
        """新しい Unit of Work を返す。"""
        ...


class StoreQueryGateway(Protocol):
    """店舗の参照・検索を担う永続化クエリポート。"""

    def get_store(self, store_id: str) -> StoreItem | None:
        """ID に一致する店舗投影を返す。"""
        ...

    def list_stores(self, query: ListStoresQuery) -> StoreListResult:
        """条件に一致する店舗投影一覧を返す。"""
        ...

    def get_history(self, store_id: StoreId) -> tuple[StoreHistoryRecord, ...] | None:
        """店舗が存在すれば変更履歴、存在しなければ None を返す。"""
        ...

    def list_operator_assignments(
        self,
        store_id: StoreId,
        as_of: date | None = None,
        recorded_as_of: AwareDatetime | None = None,
    ) -> tuple[StoreOperatorAssignment, ...] | None:
        """店舗が存在すれば開設者関係一覧（as_of / recorded_as_of 指定可）、存在しなければ None。"""
        ...
