"""店舗 API 用の公開 DTO。"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

StoreBusinessStatusDto = Literal[
    "preparing",
    "preparation_cancelled",
    "open",
    "suspended",
    "closed",
]
StoreSystemInputStatusDto = Literal["enabled", "read_only"]


class StoreCreateRequest(BaseModel):
    """店舗新規開設・過去店舗取込リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    name: str
    operator_corporation_id: str
    business_status: StoreBusinessStatusDto = "preparing"
    system_input_status: StoreSystemInputStatusDto = "enabled"
    effective_from: date | None = None
    evidence: str | None = None


class StoreRenameRequest(BaseModel):
    """店舗名称変更リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    name: str
    effective_date: date | None = None
    evidence: str | None = None


class StoreBusinessStatusChangeRequest(BaseModel):
    """店舗営業状態変更リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    business_status: StoreBusinessStatusDto
    effective_date: date | None = None
    evidence: str | None = None


class StoreSystemInputStatusChangeRequest(BaseModel):
    """店舗システム入力状態変更リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    system_input_status: StoreSystemInputStatusDto
    effective_date: date | None = None
    evidence: str | None = None


class StoreOperatorTransferRequest(BaseModel):
    """店舗の開設者法人切替リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    operator_corporation_id: str
    effective_date: date | None = None
    evidence: str | None = None


class StoreResponse(BaseModel):
    """店舗レスポンス DTO。"""

    id: str
    name: str
    business_status: StoreBusinessStatusDto
    system_input_status: StoreSystemInputStatusDto
    created_at: datetime
    updated_at: datetime
    current_operator_corporation_id: str | None = None
    valid_from: date | None = None
    valid_to: date | None = None


class StoreListResponse(BaseModel):
    """店舗一覧レスポンス DTO。"""

    items: list[StoreResponse]
    total: int


class StoreHistoryResponse(BaseModel):
    """店舗の有効期間・記録日時と当時のスナップショット。"""

    store: StoreResponse
    valid_from: date
    valid_to: date | None
    recorded_at: datetime
    kind: str
    evidence: str | None = None
    recorded_by: str | None = None


class StoreOperatorAssignmentResponse(BaseModel):
    """店舗と開設者法人の関係履歴レスポンス DTO。"""

    id: str
    store_id: str
    operator_corporation_id: str
    valid_from: date
    valid_to: date | None
    evidence: str | None = None
    recorded_at: datetime
    recorded_by: str | None = None
