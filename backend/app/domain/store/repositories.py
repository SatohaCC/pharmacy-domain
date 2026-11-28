"""店舗コンテキストの Repository 抽象定義。"""

from datetime import date
from typing import Protocol

from app.domain.store.entities import PharmacyStore, StoreOperatorAssignment
from app.domain.store.history import StoreHistory, StoreHistoryRecord
from app.domain.store.identifiers import StoreId


class StoreRepository(Protocol):
    """店舗集約と履歴を永続化するリポジトリ契約。"""

    def add(self, store: PharmacyStore, initial_record: StoreHistoryRecord) -> None:
        """新規店舗と初回履歴を保存する。"""
        ...

    def get(self, store_id: StoreId) -> PharmacyStore | None:
        """ID に一致する現在の店舗を取得する。"""
        ...

    def get_history(self, store_id: StoreId) -> StoreHistory | None:
        """ID に一致する店舗の変更履歴を取得する。"""
        ...

    def save(self, store: PharmacyStore, new_record: StoreHistoryRecord) -> None:
        """更新された店舗と追記履歴を保存する。"""
        ...

    def replace_history(self, store_id: StoreId, history: StoreHistory) -> None:
        """期間が更新された履歴を同期保存する。"""
        ...


class StoreOperatorAssignmentRepository(Protocol):
    """店舗と開設者法人の関係履歴を永続化するリポジトリ契約。"""

    def add(self, assignment: StoreOperatorAssignment) -> None:
        """開設者関係を新規保存する。"""
        ...

    def update(self, assignment: StoreOperatorAssignment) -> None:
        """終了日などが更新された開設者関係を保存する。"""
        ...

    def list_by_store(self, store_id: StoreId) -> tuple[StoreOperatorAssignment, ...]:
        """店舗に紐づく開設者関係の全履歴を開始日・記録日時順で返す。"""
        ...

    def find_active_on(self, store_id: StoreId, as_of: date) -> StoreOperatorAssignment | None:
        """指定日時点で有効な開設者関係を返す。"""
        ...
