"""店舗集約の取得と変更の保存を扱う契約。"""

from datetime import date
from typing import Protocol

from app.domain.store.entities import PharmacyStore, StoreBrandAssignment, StoreLocation
from app.domain.store.identifiers import StoreBrandAssignmentId, StoreId, StoreLocationId
from app.domain.store.value_objects import (
    StoreChangeKind,
    StoreRegistered,
    StoreSnapshot,
    StoreUpdateEvent,
)


class StoreRepository(Protocol):
    """現在投影と変更履歴を同じトランザクションで管理する。"""

    def add(self, store_id: StoreId, event: StoreRegistered) -> StoreSnapshot:
        """店舗の登録と初回イベントを保存する。"""
        ...

    def get(self, store_id: StoreId) -> PharmacyStore | None:
        """現在投影から店舗を取得する。"""
        ...

    def get_at(self, store_id: StoreId, as_of: date) -> PharmacyStore | None:
        """変更判断に使う効力日時点の店舗を取得する。"""
        ...

    def latest_effective_date(self, store_id: StoreId, kind: StoreChangeKind) -> date:
        """変更種別の最新効力日を返す。初回登録日を含む。"""
        ...

    def save(
        self, store_id: StoreId, event: StoreUpdateEvent, *, as_of_today: date
    ) -> StoreSnapshot:
        """変更イベントを追記し、更新された現在投影を返す。"""
        ...


class StoreLocationRepository(Protocol):
    """店舗の物理拠点と改訂履歴を同一トランザクションで管理する。"""

    def add(self, location: StoreLocation) -> None:
        """物理拠点と初回改訂を永続化する。"""
        ...

    def get(self, store_id: StoreId, location_id: StoreLocationId) -> StoreLocation | None:
        """店舗と拠点 ID に一致する最新の物理拠点状態を取得する。"""
        ...

    def list_by_store(self, store_id: StoreId) -> tuple[StoreLocation, ...]:
        """店舗に紐づく全物理拠点の最新状態を取得する。"""
        ...

    def save(self, location: StoreLocation) -> None:
        """物理拠点の現在投影を更新し、改訂履歴を 1 行追記する。"""
        ...


class StoreBrandAssignmentRepository(Protocol):
    """店舗への屋号割当と改訂履歴を同一トランザクションで管理する。"""

    def add(self, assignment: StoreBrandAssignment) -> None:
        """屋号割当と初回改訂を永続化する。"""
        ...

    def get(
        self, store_id: StoreId, assignment_id: StoreBrandAssignmentId
    ) -> StoreBrandAssignment | None:
        """店舗と割当 ID に一致する最新の屋号割当状態を取得する。"""
        ...

    def list_by_store(self, store_id: StoreId) -> tuple[StoreBrandAssignment, ...]:
        """店舗に紐づく全屋号割当の最新状態を取得する。"""
        ...

    def save(self, assignment: StoreBrandAssignment) -> None:
        """屋号割当の現在投影を更新し、改訂履歴を 1 行追記する。"""
        ...
