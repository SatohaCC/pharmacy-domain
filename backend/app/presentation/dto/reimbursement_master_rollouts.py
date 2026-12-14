"""算定用マスタ配信 API のリクエストとレスポンス。"""

from datetime import date

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

KIND_PATTERN = "^(drug_price|dispensing_fee|local_public|other)$"


class RegisterReimbursementMasterRolloutRequest(BaseModel):
    """算定用マスタ配信版の登録と対象店舗への配信。"""

    model_config = ConfigDict(extra="forbid")

    kind: str = Field(pattern=KIND_PATTERN)
    version: str = Field(min_length=1, max_length=64, description="バージョン識別子")
    region: str = Field(min_length=1, max_length=100, description="対象地域")
    effective_date: date = Field(description="適用日")
    store_ids: list[str] = Field(min_length=1, description="配信対象の店舗ID")
    source_reference: str | None = Field(default=None, max_length=500, description="配信元資料")
    evidence: str | None = Field(default=None, max_length=500, description="根拠メモ")


class MarkStoreMasterApplicationAppliedRequest(BaseModel):
    """店舗別適用記録を適用済みへ進める。適用日時は省略時に記録日時を使う。"""

    model_config = ConfigDict(extra="forbid")

    applied_at: AwareDatetime | None = Field(default=None, description="適用日時")
    evidence: str | None = Field(default=None, max_length=500, description="根拠メモ")


class MarkStoreMasterApplicationFailedRequest(BaseModel):
    """店舗別適用記録を配信失敗へ進める。失敗理由は必須である。"""

    model_config = ConfigDict(extra="forbid")

    failure_reason: str = Field(min_length=1, max_length=500, description="失敗理由")
    evidence: str | None = Field(default=None, max_length=500, description="根拠メモ")


class RetryStoreMasterApplicationRequest(BaseModel):
    """配信失敗の店舗別適用記録を再配信として適用予定へ戻す。"""

    model_config = ConfigDict(extra="forbid")

    evidence: str | None = Field(default=None, max_length=500, description="根拠メモ")


class StoreMasterApplicationResponse(BaseModel):
    """店舗別適用記録の詳細。適用予定・適用済み・配信失敗を status と失敗理由で区別する。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    rollout_id: str
    store_id: str
    corporation_id: str
    status: str
    failure_reason: str | None = None
    applied_at: AwareDatetime | None = None
    recorded_at: AwareDatetime | None = None
    recorded_by: str | None = None


class ReimbursementMasterRolloutResponse(BaseModel):
    """算定用マスタ配信版の詳細と店舗別適用記録。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    version: str
    region: str
    effective_date: date
    source_reference: str | None = None
    recorded_at: AwareDatetime | None = None
    recorded_by: str | None = None
    evidence: str | None = None
    store_applications: list[StoreMasterApplicationResponse] = Field(default_factory=list)


class ReimbursementMasterRolloutListResponse(BaseModel):
    """算定用マスタ配信版の一覧。"""

    model_config = ConfigDict(extra="forbid")

    items: list[ReimbursementMasterRolloutResponse]
    total: int
