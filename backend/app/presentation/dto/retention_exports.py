"""法定保存データ出力・保管管理 API のリクエストとレスポンス。"""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class RetentionExportCreateRequest(BaseModel):
    """法定保存出力の作成。"""

    model_config = ConfigDict(extra="forbid")

    corporation_id: str = Field(min_length=1)
    store_ids: list[str] = Field(min_length=1)
    record_types: list[str] = Field(min_length=1)
    retention_until: date
    custodian_name: str = Field(min_length=1)
    storage_contract_confirmed: bool = False
    evidence: str | None = None


class RetentionExportApproveRequest(BaseModel):
    """法定保存出力の承認。"""

    model_config = ConfigDict(extra="forbid")

    evidence: str | None = None


class RetentionExportOutputRequest(BaseModel):
    """法定保存出力の出力。"""

    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(min_length=1, max_length=128)
    record_counts: list[list[str | int]] = Field(default_factory=list)
    evidence: str | None = None


class RetentionExportHandoverRequest(BaseModel):
    """法定保存出力の引渡し。"""

    model_config = ConfigDict(extra="forbid")

    evidence: str | None = None


class RetentionExportReceiveRequest(BaseModel):
    """法定保存出力の受領。"""

    model_config = ConfigDict(extra="forbid")

    evidence: str | None = None


class RetentionExportRestoreRequest(BaseModel):
    """法定保存出力の復元確認。"""

    model_config = ConfigDict(extra="forbid")

    evidence: str | None = None


class RetentionExportResponse(BaseModel):
    """法定保存出力の詳細。"""

    model_config = ConfigDict(extra="forbid")

    id: str
    corporation_id: str
    store_ids: list[str]
    record_types: list[str]
    retention_until: date
    custodian_name: str
    status: str
    storage_contract_confirmed: bool = False
    record_counts: list[list[str | int]] = Field(default_factory=list)
    approved_by: str | None = None
    approved_at: datetime | None = None
    exported_at: datetime | None = None
    idempotency_key: str | None = None
    handed_over_at: datetime | None = None
    received_by: str | None = None
    received_at: datetime | None = None
    restore_verified_by: str | None = None
    restore_verified_at: datetime | None = None
    evidence: str | None = None
    recorded_by: str | None = None


class RetentionExportListResponse(BaseModel):
    """法定保存出力履歴の一覧。"""

    items: list[RetentionExportResponse]
    total: int
