"""施設基準の外部実績・適合性評価・行政届出 API のリクエストとレスポンス。"""

from datetime import date
from decimal import Decimal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class RegisterExternalSummaryRequest(BaseModel):
    """施設基準用外部実績サマリーの登録。"""

    model_config = ConfigDict(extra="forbid")

    store_id: str = Field(min_length=1, max_length=100)
    target_period_start: date
    target_period_end: date
    source_note: str = Field(min_length=1, max_length=512)
    summary_values: list[tuple[str, Decimal]] = Field(default_factory=list)


class ExternalSummaryResponse(BaseModel):
    """外部実績サマリーの詳細。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    store_id: str
    target_period_start: date
    target_period_end: date
    source_note: str
    confirmed_at: AwareDatetime
    summary_values: list[tuple[str, Decimal]]


class AssessComplianceRequest(BaseModel):
    """適合性評価の実行。根拠不足時は indeterminate を明示する。"""

    model_config = ConfigDict(extra="forbid")

    store_id: str = Field(min_length=1, max_length=100)
    requirement_version_id: str = Field(min_length=1, max_length=128)
    standard_code: str | None = Field(default=None, max_length=128)
    assessed_by: str | None = Field(default=None, max_length=512)
    reasons: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    external_summary_id: str | None = None
    group_assessment_id: str | None = None
    verified_evidence_ids: list[str] = Field(default_factory=list)


class ComplianceAssessmentResponse(BaseModel):
    """適合性評価の詳細。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    store_id: str
    requirement_version_id: str
    result: str
    assessed_at: AwareDatetime
    assessed_by: str
    reasons: list[str]
    evidence_refs: list[str]
    external_summary_id: str | None = None
    group_assessment_id: str | None = None
    verified_evidence_ids: list[str]
    effective_for_billing: bool


class ComplianceAssessmentListResponse(BaseModel):
    """適合性評価履歴の一覧。"""

    items: list[ComplianceAssessmentResponse]
    total: int


class DraftNotificationRequest(BaseModel):
    """行政届出の下書き作成。"""

    model_config = ConfigDict(extra="forbid")

    store_id: str = Field(min_length=1, max_length=100)
    requirement_version_id: str = Field(min_length=1, max_length=128)
    kind: str = Field(default="new", pattern="^(new|change|withdrawal)$")
    assessment_id: str | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    applicable_from: date | None = None
    applicable_to: date | None = None


class SubmitNotificationRequest(BaseModel):
    """行政届出の提出。提出時点の根拠を固定する。"""

    model_config = ConfigDict(extra="forbid")

    evidence_refs: list[str] | None = None
    assessment_id: str | None = None


class NotificationResponse(BaseModel):
    """行政届出の詳細。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    status: str
    store_id: str
    requirement_version_id: str
    assessment_id: str | None = None
    evidence_refs: list[str]
    applicable_from: date | None = None
    applicable_to: date | None = None
    submitted_at: AwareDatetime | None = None
    confirmed_at: AwareDatetime | None = None
    withdrawn_at: AwareDatetime | None = None
    history: list[str]
    effective_for_billing: bool


class NotificationListResponse(BaseModel):
    """行政届出一覧。"""

    items: list[NotificationResponse]
    total: int
