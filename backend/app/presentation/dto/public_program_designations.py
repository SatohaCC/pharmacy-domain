"""公費負担医療・労災・介護指定 API のリクエストとレスポンス。"""

from datetime import date

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool

KIND_PATTERN = (
    "^(public_assistance|independence_support_mental|independence_support_rehabilitation|"
    "independence_support_development|intractable_disease|tuberculosis|"
    "workers_compensation|long_term_care|other)$"
)


class RegisterPublicProgramDesignationRequest(BaseModel):
    """公費負担医療・労災・介護指定の新規登録。"""

    model_config = ConfigDict(extra="forbid")

    kind: str = Field(pattern=KIND_PATTERN)
    number: str = Field(min_length=1, max_length=100)
    authority: str = Field(min_length=1, max_length=200)
    valid_from: date
    valid_to: date | None = Field(default=None, description="適用終了日。この日を含まない。")
    confirmed: StrictBool = False
    predecessor_id: str | None = Field(default=None, min_length=1)
    evidence: str | None = Field(default=None, max_length=500)


class UpdatePublicProgramDesignationRequest(BaseModel):
    """公費負担医療・労災・介護指定の改訂。制度種別は変更しない。"""

    model_config = ConfigDict(extra="forbid")

    number: str = Field(min_length=1, max_length=100)
    authority: str = Field(min_length=1, max_length=200)
    valid_from: date
    valid_to: date | None = Field(default=None, description="適用終了日。この日を含まない。")
    confirmed: StrictBool
    evidence: str | None = Field(default=None, max_length=500)


class PublicProgramDesignationResponse(BaseModel):
    """公費負担医療・労災・介護指定の詳細。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    store_id: str
    corporation_id: str
    kind: str
    number: str
    authority: str
    valid_from: date
    valid_to: date | None = None
    confirmed: bool
    predecessor_id: str | None = None
    recorded_at: AwareDatetime
    evidence: str | None = None
    recorded_by: str | None = None


class PublicProgramDesignationListResponse(BaseModel):
    """公費負担医療・労災・介護指定の一覧。"""

    items: list[PublicProgramDesignationResponse]
    total: int
