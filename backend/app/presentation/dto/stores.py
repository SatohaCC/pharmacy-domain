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
    corporation_id: str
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


class StoreCorporationTransferRequest(BaseModel):
    """店舗の所属法人（開設者）切替リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    corporation_id: str
    effective_date: date | None = None
    evidence: str | None = None


class StoreResponse(BaseModel):
    """店舗レスポンス DTO。"""

    id: str
    corporation_id: str
    name: str
    business_status: StoreBusinessStatusDto
    system_input_status: StoreSystemInputStatusDto
    created_at: datetime
    updated_at: datetime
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


class StoreCorporationPeriodResponse(BaseModel):
    """店舗の所属法人（開設者）有効期間履歴レスポンス DTO。"""

    store_id: str
    corporation_id: str
    valid_from: date
    valid_to: date | None
    evidence: str | None = None
    recorded_at: datetime
    recorded_by: str | None = None
