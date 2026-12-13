"""データ承継 API のリクエストとレスポンス。"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SuccessionInitiateRequest(BaseModel):
    """データ承継の下書き作成。"""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["business_transfer", "absorption_merger", "incorporation"]
    source_corporation_id: str = Field(min_length=1)
    target_corporation_id: str = Field(min_length=1)
    migration_date: date
    store_id_continuity: Literal["continue_existing", "issue_new"]
    store_ids: list[str] = Field(min_length=1)
    record_types: list[str] = Field(min_length=1)
    consent_policy: Literal["patient_consent", "joint_use"]
    evidence: str | None = None


class SuccessionApproveRequest(BaseModel):
    """データ承継の承認。"""

    model_config = ConfigDict(extra="forbid")

    evidence: str | None = None


class SuccessionExecuteRequest(BaseModel):
    """データ承継の実行。"""

    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(min_length=1, max_length=128)
    evidence: str | None = None


class SuccessionCopyRequest(BaseModel):
    """店舗単位のコピー結果の記録。"""

    model_config = ConfigDict(extra="forbid")

    source_store_id: str = Field(min_length=1)
    target_store_id: str = Field(min_length=1)


class SuccessionResponse(BaseModel):
    """データ承継の詳細。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    source_corporation_id: str
    target_corporation_id: str
    migration_date: date
    store_id_continuity: str
    store_ids: list[str]
    record_types: list[str]
    consent_policy: str
    status: str
    approved_by: str | None = None
    approved_at: datetime | None = None
    executed_at: datetime | None = None
    idempotency_key: str | None = None
    copied_store_ids: list[str] = Field(default_factory=list)
    pending_store_ids: list[str] = Field(default_factory=list)
    id_mapping: list[list[str]] = Field(default_factory=list)
    evidence: str | None = None
    recorded_by: str | None = None


class SuccessionListResponse(BaseModel):
    """承継履歴の一覧。"""

    items: list[SuccessionResponse]
    total: int


class SuccessionRetroactiveCheckResponse(BaseModel):
    """遡及修正の可否照会結果。"""

    model_config = ConfigDict(extra="forbid")

    allowed: bool
