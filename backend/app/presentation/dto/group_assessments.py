"""同一グループ判定と4点セット API のリクエストとレスポンス。"""

from datetime import date

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class GroupAssessmentConfirmRequest(BaseModel):
    """報酬算定上の同一グループの確定。"""

    model_config = ConfigDict(extra="forbid")

    regime_version: str = Field(min_length=1, max_length=64)
    basis_date: date
    target_corporation_ids: list[str] = Field(min_length=1)
    evidence: str = Field(min_length=1, max_length=1000)


class GroupAssessmentResponse(BaseModel):
    """同一グループ判定の詳細。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    regime_version: str
    basis_date: date
    target_corporation_ids: list[str]
    member_corporation_ids: list[str]
    status: str
    created_at: AwareDatetime
    confirmed_at: AwareDatetime | None = None
    confirmed_by: str | None = None
    evidence: str | None = None
    recorded_by: str | None = None


class GroupAssessmentListResponse(BaseModel):
    """判定履歴の一覧。"""

    items: list[GroupAssessmentResponse]
    total: int


class FourPointSetResponse(BaseModel):
    """調剤実施日時点の4点セット。"""

    model_config = ConfigDict(extra="forbid")

    store_id: str
    as_of: date
    recorded_as_of: AwareDatetime | None = None
    opener_corporation_id: str
    opener_corporation_name: str
    managing_pharmacist_staff_id: str | None = None
    managing_pharmacist_name: str | None = None
    insurance_pharmacy_code: str | None = None
    confirmed_facility_standards: list[str]
