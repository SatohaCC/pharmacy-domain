"""店舗 API 用の公開 DTO。"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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
    brand_id: str = Field(min_length=1)


class StoreRenameRequest(BaseModel):
    """店舗名称変更リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    name: str
    effective_date: date | None = None
    evidence: str | None = None


class StoreSettingsRequest(BaseModel):
    """店舗設定で変更した項目をまとめて受け取る。"""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    business_status: StoreBusinessStatusDto | None = None
    system_input_status: StoreSystemInputStatusDto | None = None
    evidence: str | None = Field(default=None, max_length=500)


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
    brand_name: str | None = None
    pharmacy_name: str = ""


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


class StoreLocationCreateRequest(BaseModel):
    """物理拠点新規登録リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    address: str
    section: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    has_privacy_counter: bool = False
    is_smoke_free_premises: bool = False
    is_independent_from_medical_institution: bool = False
    valid_from: date | None = None
    valid_to: date | None = None
    evidence: str | None = None


class StoreLocationRelocateRequest(BaseModel):
    """物理拠点移転リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    address: str
    section: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    has_privacy_counter: bool = False
    is_smoke_free_premises: bool = False
    is_independent_from_medical_institution: bool = False
    effective_date: date | None = None
    evidence: str | None = None


class StoreLocationUpdateRequest(BaseModel):
    """物理拠点の所在地詳細・設備・確認状態更新リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    address: str | None = None
    section: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    has_privacy_counter: bool | None = None
    is_smoke_free_premises: bool | None = None
    is_independent_from_medical_institution: bool | None = None
    evidence: str | None = None


class StoreLocationResponse(BaseModel):
    """物理拠点レスポンス DTO。"""

    id: str
    store_id: str
    address: str
    section: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    has_privacy_counter: bool
    is_smoke_free_premises: bool
    is_independent_from_medical_institution: bool
    valid_from: date
    valid_to: date | None = None
    evidence: str | None = None
    recorded_at: datetime
    recorded_by: str | None = None


class StoreBrandCreateRequest(BaseModel):
    """店舗屋号新規登録リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    brand_name: str | None = None
    brand_id: str | None = Field(default=None, min_length=1)
    valid_from: date | None = None
    valid_to: date | None = None
    evidence: str | None = None


class StoreBrandSwitchRequest(BaseModel):
    """店舗屋号切替リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    brand_name: str | None = None
    brand_id: str | None = Field(default=None, min_length=1)
    effective_date: date | None = None
    evidence: str | None = None


class StoreBrandEndRequest(BaseModel):
    """店舗屋号終了リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    valid_to: date
    evidence: str | None = None


class StoreBrandAssignmentResponse(BaseModel):
    """店舗屋号割当レスポンス DTO。"""

    id: str
    store_id: str
    brand_name: str
    valid_from: date
    valid_to: date | None = None
    evidence: str | None = None
    recorded_at: datetime
    recorded_by: str | None = None
    catalog_brand_id: str | None = None
