"""定期行政報告・医療安全点検 API のリクエストとレスポンス。"""

from datetime import date

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class DraftPeriodicReportRequest(BaseModel):
    """定期行政報告の下書き作成。"""

    model_config = ConfigDict(extra="forbid")

    store_id: str = Field(min_length=1, max_length=100)
    kind: str = Field(pattern="^(g_mis|narcotics_annual|july_periodic)$")
    target_period_start: date
    target_period_end: date
    submission_deadline: date
    recipient: str = Field(min_length=1, max_length=512)
    submission_copy_refs: list[str] = Field(default_factory=list)


class SubmitPeriodicReportRequest(BaseModel):
    """定期行政報告の提出。提出控えを固定する。"""

    model_config = ConfigDict(extra="forbid")

    submission_copy_refs: list[str] | None = None


class ReturnPeriodicReportRequest(BaseModel):
    """定期行政報告の差戻し。差戻し理由を記録する。"""

    model_config = ConfigDict(extra="forbid")

    return_reason: str = Field(min_length=1, max_length=512)


class PeriodicReportResponse(BaseModel):
    """定期行政報告の詳細。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    status: str
    store_id: str
    target_period_start: date
    target_period_end: date
    submission_deadline: date
    recipient: str
    submission_copy_refs: list[str]
    submitted_at: AwareDatetime | None = None
    accepted_at: AwareDatetime | None = None
    returned_at: AwareDatetime | None = None
    return_reason: str | None = None
    history: list[str]
    is_accepted: bool


class PeriodicReportListResponse(BaseModel):
    """定期行政報告の一覧。"""

    items: list[PeriodicReportResponse]
    total: int


class InspectionItemRequest(BaseModel):
    """医療安全点検項目の登録。"""

    model_config = ConfigDict(extra="forbid")

    item_code: str = Field(min_length=1, max_length=512)
    item_name: str = Field(min_length=1, max_length=512)
    result: str = Field(pattern="^(compliant|non_compliant|not_applicable)$")
    note: str | None = Field(default=None, max_length=512)


class RecordInspectionRequest(BaseModel):
    """医療安全点検結果の記録。"""

    model_config = ConfigDict(extra="forbid")

    store_id: str = Field(min_length=1, max_length=100)
    target_period_start: date
    target_period_end: date
    guideline_ref: str = Field(min_length=1, max_length=512)
    items: list[InspectionItemRequest] = Field(min_length=1)
    procedure_refs: list[str] = Field(default_factory=list)
    findings: list[str] = Field(default_factory=list)
    inspected_by: str | None = Field(default=None, max_length=512)


class InspectionItemResponse(BaseModel):
    """医療安全点検項目の詳細。"""

    model_config = ConfigDict(extra="forbid")

    item_code: str
    item_name: str
    result: str
    note: str | None = None


class MedicalSafetyInspectionResponse(BaseModel):
    """医療安全点検記録の詳細。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    store_id: str
    target_period_start: date
    target_period_end: date
    inspected_at: AwareDatetime
    inspected_by: str
    guideline_ref: str
    procedure_refs: list[str]
    findings: list[str]
    items: list[InspectionItemResponse]
    has_non_compliance: bool


class MedicalSafetyInspectionListResponse(BaseModel):
    """医療安全点検記録の一覧。"""

    items: list[MedicalSafetyInspectionResponse]
    total: int
