"""店舗集約の取得と変更の保存を扱う契約。"""

from datetime import date
from typing import Protocol

from app.domain.store.entities import PharmacyStore
from app.domain.store.identifiers import StoreId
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
