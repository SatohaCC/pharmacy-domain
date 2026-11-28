"""店舗ユースケースの公開入出力モデルと Inbound Port。Presentation から Domain を隠蔽する。"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, Protocol

StoreBusinessStatusLiteral = Literal[
    "preparing",
    "preparation_cancelled",
    "open",
    "suspended",
    "closed",
]
StoreSystemInputStatusLiteral = Literal["enabled", "read_only"]
StoreChangeKindLiteral = Literal[
    "registration",
    "name_change",
    "status_change",
    "system_input_status_change",
]


@dataclass(frozen=True, slots=True)
class RegisterStoreInput:
    """店舗登録（新規開設・過去店舗取込）コマンドの入力。"""

    name: str
    operator_corporation_id: str
    business_status: StoreBusinessStatusLiteral = "preparing"
    system_input_status: StoreSystemInputStatusLiteral = "enabled"
    effective_from: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class RenameStoreInput:
    """店舗名称変更コマンドの入力。"""

    name: str
    effective_date: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ChangeStoreBusinessStatusInput:
    """店舗営業状態変更コマンドの入力。"""

    business_status: StoreBusinessStatusLiteral
    effective_date: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ChangeStoreSystemInputStatusInput:
    """店舗システム入力状態変更コマンドの入力。"""

    system_input_status: StoreSystemInputStatusLiteral
    effective_date: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class TransferStoreOperatorInput:
    """店舗の開設者法人切替コマンドの入力。"""

    operator_corporation_id: str
    effective_date: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ListStoresQuery:
    """店舗一覧取得クエリの検索条件。"""

    operator_corporation_id: str | None = None
    business_status: StoreBusinessStatusLiteral | None = None
    query: str | None = None


@dataclass(frozen=True, slots=True)
class StoreOperatorAssignmentItem:
    """店舗と開設者法人の関係履歴の公開用読み取り結果。"""

    id: str
    store_id: str
    operator_corporation_id: str
    valid_from: date
    valid_to: date | None
    evidence: str | None
    recorded_at: datetime
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class StoreItem:
    """店舗の公開用読み取り結果。"""

    id: str
    name: str
    business_status: str
    system_input_status: str
    created_at: datetime
    updated_at: datetime
    current_operator_corporation_id: str | None = None
    valid_from: date | None = None
    valid_to: date | None = None


@dataclass(frozen=True, slots=True)
class StoreListResult:
    """店舗一覧の公開用読み取り結果。"""

    items: tuple[StoreItem, ...]
    total: int


@dataclass(frozen=True, slots=True)
class StoreHistoryItem:
    """有効期間・記録日時・根拠を持つ店舗の履歴項目。"""

    store: StoreItem
    valid_from: date
    valid_to: date | None
    recorded_at: datetime
    kind: str
    evidence: str | None = None
    recorded_by: str | None = None


class StoreCommandPort(Protocol):
    """店舗の登録・変更・開設者切替を実行する Inbound Port。"""

    def register_store(self, data: RegisterStoreInput) -> StoreItem:
        """店舗を新規開設または過去店舗として登録する。"""
        ...

    def rename_store(self, store_id: str, data: RenameStoreInput) -> StoreItem:
        """店舗名を変更する。"""
        ...

    def change_business_status(
        self, store_id: str, data: ChangeStoreBusinessStatusInput
    ) -> StoreItem:
        """店舗の営業状態を変更する。"""
        ...

    def change_system_input_status(
        self, store_id: str, data: ChangeStoreSystemInputStatusInput
    ) -> StoreItem:
        """店舗のシステム入力状態を変更する。"""
        ...

    def transfer_operator(
        self, store_id: str, data: TransferStoreOperatorInput
    ) -> StoreOperatorAssignmentItem:
        """店舗の開設者法人を切替日 D で切り替える。"""
        ...


class StoreQueryPort(Protocol):
    """店舗の参照・検索・履歴復元を担う Inbound Port。"""

    def get_store(self, store_id: str) -> StoreItem:
        """現在の店舗詳細を取得する。"""
        ...

    def get_store_at(
        self,
        store_id: str,
        as_of: date,
        recorded_as_of: datetime | None = None,
    ) -> StoreHistoryItem:
        """指定日・指定記録時点の店舗状態を復元する。"""
        ...

    def list_stores(self, query: ListStoresQuery) -> StoreListResult:
        """検索条件に一致する店舗一覧を取得する。"""
        ...

    def list_history(self, store_id: str) -> tuple[StoreHistoryItem, ...]:
        """店舗の変更履歴を追記順で取得する。"""
        ...

    def list_operator_assignments(
        self,
        store_id: str,
        as_of: date | None = None,
        recorded_as_of: datetime | None = None,
    ) -> tuple[StoreOperatorAssignmentItem, ...]:
        """店舗の開設者履歴一覧（as_of / recorded_as_of 指定時はその時点の有効割当）を取得する。"""
        ...
