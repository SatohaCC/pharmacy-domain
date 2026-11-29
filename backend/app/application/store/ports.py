"""店舗ユースケースが所有する Outbound Port 定義。"""

from datetime import date
from types import TracebackType
from typing import Protocol

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.application.store.contracts import (
    CorporationStoreBrandItem,
    ListStoresQuery,
    StoreItem,
    StoreListResult,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import StoreBrandAssignment, StoreLocation
from app.domain.store.history import StoreHistory
from app.domain.store.identifiers import StoreBrandAssignmentId, StoreId, StoreLocationId
from app.domain.store.repositories import (
    StoreBrandAssignmentRepository,
    StoreLocationRepository,
    StoreRepository,
)
from app.domain.store.value_objects import StoreBrandAssignmentRevision, StoreLocationRevision


class OperatorCorporationLookup(Protocol):
    """所属法人の存在と存続状態を照会する読み取り専用ポート。"""

    def get_status(self, corporation_id: str) -> str | None:
        """法人が存在すれば存続状態文字列（active/dissolved/merged_out）、なければ None。"""
        ...


class CorporationStoreBrandRepository(Protocol):
    """法人別の屋号とその店舗割当を操作する。"""

    def get(self, brand_id: str) -> CorporationStoreBrandItem | None: ...

    def add(self, brand: CorporationStoreBrandItem) -> None: ...

    def link(self, assignment_id: str, brand_id: str) -> None: ...

    def linked_brand_id(self, assignment_id: str) -> str | None: ...


class StoreUnitOfWork(Protocol):
    """店舗更新の原子性境界を表す Unit of Work 契約。"""

    @property
    def stores(self) -> StoreRepository:
        """同一トランザクション内の店舗リポジトリを返す。"""
        ...

    @property
    def brands(self) -> StoreBrandAssignmentRepository: ...

    @property
    def brand_catalog(self) -> CorporationStoreBrandRepository: ...

    @property
    def corporation_lookup(self) -> OperatorCorporationLookup:
        """同一トランザクション内の所属法人照会ポートを返す。"""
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

    def set_audit(self, audit: AuditMetadata) -> None:
        """現在の操作に付随する監査メタデータを設定する。"""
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

    def get_store_history(self, store_id: StoreId) -> AuditedAggregate[StoreHistory] | None:
        """店舗が存在すれば変更履歴と監査メタデータ、存在しなければ None を返す。"""
        ...


class StoreLocationUnitOfWork(StoreUnitOfWork, Protocol):
    """店舗と物理拠点の更新を同一トランザクション境界に置く。"""

    @property
    def locations(self) -> StoreLocationRepository:
        """同一トランザクション内の物理拠点リポジトリを返す。"""
        ...

    def __enter__(self) -> StoreLocationUnitOfWork: ...


class StoreLocationUnitOfWorkFactory(Protocol):
    """操作ごとの StoreLocationUnitOfWork を生成するファクトリ。"""

    def __call__(self) -> StoreLocationUnitOfWork: ...


class StoreBrandUnitOfWork(StoreUnitOfWork, Protocol):
    """店舗と屋号割当の更新を同一トランザクション境界に置く。"""

    def __enter__(self) -> StoreBrandUnitOfWork: ...


class StoreBrandUnitOfWorkFactory(Protocol):
    """操作ごとの StoreBrandUnitOfWork を生成するファクトリ。"""

    def __call__(self) -> StoreBrandUnitOfWork: ...


class StoreLocationQueryGateway(Protocol):
    """物理拠点の参照・時点照会・履歴取得を担うクエリゲートウェイ。"""

    def store_exists(self, store_id: StoreId) -> bool:
        """対象店舗が存在するかを返す。"""
        ...

    def list_locations(
        self,
        store_id: StoreId,
        *,
        as_of: date | None = None,
        recorded_as_of: AwareDatetime | None = None,
    ) -> tuple[AuditedAggregate[StoreLocation], ...]:
        """店舗の物理拠点一覧（有効日・記録時点絞り込み可）を返す。"""
        ...

    def list_revisions(
        self, store_id: StoreId, location_id: StoreLocationId
    ) -> tuple[tuple[StoreLocationRevision, AuditMetadata], ...]:
        """指定物理拠点の改訂履歴と監査メタデータを記録日時昇順で返す。"""
        ...


class StoreBrandQueryGateway(Protocol):
    """店舗屋号の参照・時点照会・履歴取得を担うクエリゲートウェイ。"""

    def list_corporation_brands(
        self, corporation_id: str
    ) -> tuple[CorporationStoreBrandItem, ...]: ...

    def store_exists(self, store_id: StoreId) -> bool:
        """対象店舗が存在するかを返す。"""
        ...

    def list_brands(
        self,
        store_id: StoreId,
        *,
        as_of: date | None = None,
        recorded_as_of: AwareDatetime | None = None,
    ) -> tuple[AuditedAggregate[StoreBrandAssignment], ...]:
        """店舗の屋号割当一覧（有効日・記録時点絞り込み可）を返す。"""
        ...

    def list_revisions(
        self, store_id: StoreId, assignment_id: StoreBrandAssignmentId
    ) -> tuple[tuple[StoreBrandAssignmentRevision, AuditMetadata], ...]:
        """指定屋号割当の改訂履歴と監査メタデータを記録日時昇順で返す。"""
        ...
