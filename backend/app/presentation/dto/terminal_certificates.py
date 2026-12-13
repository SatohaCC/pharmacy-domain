"""端末クライアント証明書 API の Pydantic DTO 定義。"""

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class TerminalCertificateResponse(BaseModel):
    """端末クライアント証明書レスポンス DTO（秘密鍵は含まない）。"""

    id: str
    tenant_id: str
    terminal_label: str
    fingerprint: str
    serial: str
    issuer: str | None = None
    subject: str | None = None
    valid_from: AwareDatetime
    valid_to: AwareDatetime
    status: Literal["active", "revoked"]
    issued_at: AwareDatetime
    issued_by: str | None = None
    revoked_at: AwareDatetime | None = None
    revoked_by: str | None = None
    revocation_reason: str | None = None
    replaced_by_certificate_id: str | None = None
    notes: str | None = None


class TerminalCertificateListResponse(BaseModel):
    """端末クライアント証明書一覧レスポンス DTO。"""

    items: list[TerminalCertificateResponse]
    total: int


class IssueTerminalCertificateRequest(BaseModel):
    """端末クライアント証明書の台帳登録リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    terminal_label: str = Field(min_length=1, max_length=100)
    fingerprint: str = Field(min_length=64, max_length=64)
    serial: str = Field(min_length=1, max_length=128)
    valid_to: AwareDatetime
    valid_from: AwareDatetime | None = None
    issuer: str | None = Field(default=None, max_length=500)
    subject: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=500)


class VendorIssueTerminalCertificateRequest(IssueTerminalCertificateRequest):
    """ベンダー向け端末証明書登録リクエスト DTO（対象法人を指定する）。"""

    tenant_id: str = Field(min_length=1)


class RenewTerminalCertificateRequest(BaseModel):
    """端末クライアント証明書の更新切替リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    fingerprint: str = Field(min_length=64, max_length=64)
    serial: str = Field(min_length=1, max_length=128)
    valid_to: AwareDatetime
    valid_from: AwareDatetime | None = None
    issuer: str | None = Field(default=None, max_length=500)
    subject: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=500)
    revocation_reason: str | None = Field(default=None, max_length=500)


class RevokeTerminalCertificateRequest(BaseModel):
    """端末クライアント証明書の失効リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)
