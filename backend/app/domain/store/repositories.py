"""店舗コンテキストの Repository 抽象定義。"""

from datetime import date
from typing import Protocol

from app.domain.store.entities import PharmacyStore
from app.domain.store.identifiers import StoreId


class StoreRepository(Protocol):
    """店舗集約をイベント履歴ごと永続化するリポジトリ契約。"""

    def add(self, store: PharmacyStore, *, as_of_today: date) -> None:
        """新規店舗と初回イベントを保存する。"""
        ...

    def get(self, store_id: StoreId) -> PharmacyStore | None:
        """ID に一致する店舗集約をイベント履歴から復元して返す。"""
        ...

    def save(self, store: PharmacyStore, *, as_of_today: date) -> None:
        """更新された店舗集約（最新スナップショット投影＋未保存イベント追記）を保存する。"""
        ...
