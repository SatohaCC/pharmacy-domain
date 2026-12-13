"""端末クライアント証明書 DTO とユースケース入出力の変換マッパー。"""

from app.application.auth.contracts import (
    IssueTerminalCertificateInput,
    RenewTerminalCertificateInput,
    RevokeTerminalCertificateInput,
    TerminalCertificateListResult,
    TerminalCertificateView,
)
from app.presentation.dto.terminal_certificates import (
    IssueTerminalCertificateRequest,
    RenewTerminalCertificateRequest,
    RevokeTerminalCertificateRequest,
    TerminalCertificateListResponse,
    TerminalCertificateResponse,
)


def to_issue_terminal_certificate_input(
    payload: IssueTerminalCertificateRequest, tenant_id: str
) -> IssueTerminalCertificateInput:
    """登録 DTO をユースケース入力へ変換する。"""
    return IssueTerminalCertificateInput(
        tenant_id=tenant_id,
        terminal_label=payload.terminal_label,
        fingerprint=payload.fingerprint,
        serial=payload.serial,
        valid_to=payload.valid_to,
        valid_from=payload.valid_from,
        issuer=payload.issuer,
        subject=payload.subject,
        notes=payload.notes,
    )


def to_renew_terminal_certificate_input(
    payload: RenewTerminalCertificateRequest,
) -> RenewTerminalCertificateInput:
    """更新切替 DTO をユースケース入力へ変換する。"""
    return RenewTerminalCertificateInput(
        fingerprint=payload.fingerprint,
        serial=payload.serial,
        valid_to=payload.valid_to,
        valid_from=payload.valid_from,
        issuer=payload.issuer,
        subject=payload.subject,
        notes=payload.notes,
        revocation_reason=payload.revocation_reason,
    )


def to_revoke_terminal_certificate_input(
    payload: RevokeTerminalCertificateRequest,
) -> RevokeTerminalCertificateInput:
    """失効 DTO をユースケース入力へ変換する。"""
    return RevokeTerminalCertificateInput(reason=payload.reason)


def to_terminal_certificate_response(view: TerminalCertificateView) -> TerminalCertificateResponse:
    """公開用証明書表現をレスポンス DTO へ変換する。"""
    return TerminalCertificateResponse(
        id=view.id,
        tenant_id=view.tenant_id,
        terminal_label=view.terminal_label,
        fingerprint=view.fingerprint,
        serial=view.serial,
        issuer=view.issuer,
        subject=view.subject,
        valid_from=view.valid_from,
        valid_to=view.valid_to,
        status=view.status,
        issued_at=view.issued_at,
        issued_by=view.issued_by,
        revoked_at=view.revoked_at,
        revoked_by=view.revoked_by,
        revocation_reason=view.revocation_reason,
        replaced_by_certificate_id=view.replaced_by_certificate_id,
        notes=view.notes,
    )


def to_terminal_certificate_list_response(
    result: TerminalCertificateListResult,
) -> TerminalCertificateListResponse:
    """証明書一覧結果をレスポンス DTO へ変換する。"""
    return TerminalCertificateListResponse(
        items=[to_terminal_certificate_response(view) for view in result.items],
        total=result.total,
    )
