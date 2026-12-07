"""法人間関係 API のリクエストとレスポンス。"""

from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from pydantic.json_schema import SkipJsonSchema

RelationKind = Literal["parent_child", "affiliate", "fc_vc"]
_Omitted = Annotated[None, SkipJsonSchema()]


class CorporateRelationCreateRequest(BaseModel):
    """法人間関係の登録。親子の関係元に親法人を指定する。"""

    model_config = ConfigDict(extra="forbid")

    source_corporation_id: str
    target_corporation_id: str
    relation_type: RelationKind
    valid_from: date
    valid_to: date | None = None
    evidence: str


class CorporateRelationCorrectionRequest(BaseModel):
    """部分訂正。終了日に null を指定すると終了未定となる。"""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"minProperties": 1})

    valid_from: date | _Omitted = Field(default_factory=lambda: None)
    valid_to: date | None = None
    evidence: str | _Omitted = Field(default_factory=lambda: None)


class CorporateRelationEndRequest(BaseModel):
    """効力終了日と根拠を指定して法人間関係を終了する。"""

    model_config = ConfigDict(extra="forbid")

    valid_to: date
    evidence: str


class CorporateRelationRevisionResponse(BaseModel):
    """法人間関係の改訂一件。"""

    valid_from: date
    valid_to: date | None
    evidence: str
    recorded_at: AwareDatetime
    recorded_by: str | None = None


class CorporateRelationResponse(CorporateRelationRevisionResponse):
    """法人間関係の詳細。"""

    id: str
    source_corporation_id: str
    target_corporation_id: str
    relation_type: RelationKind


class CorporateRelationListResponse(BaseModel):
    """指定条件に一致する法人間関係の一覧。"""

    items: list[CorporateRelationResponse]
    total: int


class TenantCorporateRelationResponse(BaseModel):
    """法人テナント向け自法人関連の法人間関係（閲覧専用）。"""

    id: str
    source_corporation_id: str
    source_corporation_name: str
    target_corporation_id: str
    target_corporation_name: str
    relation_type: RelationKind
    valid_from: date
    valid_to: date | None
    evidence: str
    recorded_at: AwareDatetime


class TenantCorporateRelationListResponse(BaseModel):
    """法人テナント向け自法人関連の法人間関係一覧。"""

    items: list[TenantCorporateRelationResponse]
    total: int
