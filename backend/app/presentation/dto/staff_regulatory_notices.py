"""薬剤師異動届出 API のリクエストとレスポンス。"""

from datetime import date

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class DraftPharmacistNoticeRequest(BaseModel):
    """薬剤師異動届出の下書き作成。"""

    model_config = ConfigDict(extra="forbid")

    staff_id: str = Field(min_length=1, max_length=100)
    store_id: str = Field(min_length=1, max_length=100)
    movement_kind: str = Field(pattern="^(hire|resignation|transfer|managing_pharmacist_change)$")
    recipient_kind: str = Field(
        pattern="^(regional_bureau|health_center|public_assistance|independence_support|other)$"
    )
    recipient: str = Field(min_length=1, max_length=512)
    effective_date: date
    submission_deadline: date
    submission_copy_refs: list[str] = Field(default_factory=list)


class SubmitPharmacistNoticeRequest(BaseModel):
    """薬剤師異動届出の提出。提出控えを固定する。"""

    model_config = ConfigDict(extra="forbid")

    submission_copy_refs: list[str] | None = None


class ReturnPharmacistNoticeRequest(BaseModel):
    """薬剤師異動届出の差戻し。差戻し理由を記録する。"""

    model_config = ConfigDict(extra="forbid")

    return_reason: str = Field(min_length=1, max_length=512)


class PharmacistNoticeResponse(BaseModel):
    """薬剤師異動届出の詳細。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    staff_id: str
    store_id: str
    movement_kind: str
    recipient_kind: str
    recipient: str
    effective_date: date
    submission_deadline: date
    status: str
    submission_copy_refs: list[str]
    submitted_at: AwareDatetime | None = None
    accepted_at: AwareDatetime | None = None
    returned_at: AwareDatetime | None = None
    return_reason: str | None = None
    history: list[str]
    is_accepted: bool


class PharmacistNoticeListResponse(BaseModel):
    """薬剤師異動届出の一覧。"""

    items: list[PharmacistNoticeResponse]
    total: int
