"""端末クライアント証明書管理 API ルーター（法人・ベンダー）。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.application.auth.contracts import (
    AuthPrincipal,
    TerminalCertificateCommandPort,
    TerminalCertificateQueryPort,
)
from app.presentation.dependencies import (
    get_terminal_certificate_commands,
    get_terminal_certificate_queries,
    require_role,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.terminal_certificates import (
    IssueTerminalCertificateRequest,
    RenewTerminalCertificateRequest,
    RevokeTerminalCertificateRequest,
    TerminalCertificateListResponse,
    TerminalCertificateResponse,
    VendorIssueTerminalCertificateRequest,
)
from app.presentation.mappers.terminal_certificates import (
    to_issue_terminal_certificate_input,
    to_renew_terminal_certificate_input,
    to_revoke_terminal_certificate_input,
    to_terminal_certificate_list_response,
    to_terminal_certificate_response,
)

router = APIRouter(prefix="/api/tenant/terminal-certificates", tags=["terminal-certificates"])
vendor_router = APIRouter(
    prefix="/api/vendor/terminal-certificates", tags=["vendor-terminal-certificates"]
)

_TenantAdmin = Annotated[
    AuthPrincipal,
    Depends(require_role("tenant_admin", scope_type="tenant")),
]
_VendorStaff = Annotated[AuthPrincipal, Depends(require_vendor_user)]


@router.get(
    "",
    response_model=TerminalCertificateListResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
def list_tenant_terminal_certificates(
    principal: _TenantAdmin,
    queries: Annotated[TerminalCertificateQueryPort, Depends(get_terminal_certificate_queries)],
) -> TerminalCertificateListResponse:
    """自法人の端末証明書一覧（失効済みを含む切替履歴）を返す。"""
    assert principal.tenant_id is not None
    result = queries.list_certificates(principal.user_id, principal.tenant_id)
    return to_terminal_certificate_list_response(result)


@router.get(
    "/{certificate_id}",
    response_model=TerminalCertificateResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
)
def get_tenant_terminal_certificate(
    certificate_id: str,
    principal: _TenantAdmin,
    queries: Annotated[TerminalCertificateQueryPort, Depends(get_terminal_certificate_queries)],
) -> TerminalCertificateResponse:
    """自法人の端末証明書を1件取得する。"""
    return to_terminal_certificate_response(
        queries.get_certificate(principal.user_id, certificate_id)
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=TerminalCertificateResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    dependencies=[Depends(verify_csrf_origin)],
)
def issue_tenant_terminal_certificate(
    payload: IssueTerminalCertificateRequest,
    principal: _TenantAdmin,
    commands: Annotated[TerminalCertificateCommandPort, Depends(get_terminal_certificate_commands)],
) -> TerminalCertificateResponse:
    """自法人の端末証明書メタデータを台帳登録する（法人管理者のみ）。"""
    assert principal.tenant_id is not None
    created = commands.issue_certificate(
        principal.user_id,
        to_issue_terminal_certificate_input(payload, principal.tenant_id),
    )
    return to_terminal_certificate_response(created)


@router.post(
    "/{certificate_id}/renew",
    status_code=status.HTTP_201_CREATED,
    response_model=TerminalCertificateResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    dependencies=[Depends(verify_csrf_origin)],
)
def renew_tenant_terminal_certificate(
    certificate_id: str,
    payload: RenewTerminalCertificateRequest,
    principal: _TenantAdmin,
    commands: Annotated[TerminalCertificateCommandPort, Depends(get_terminal_certificate_commands)],
) -> TerminalCertificateResponse:
    """自法人の端末証明書を更新切替する（法人管理者のみ）。"""
    renewed = commands.renew_certificate(
        principal.user_id,
        certificate_id,
        to_renew_terminal_certificate_input(payload),
    )
    return to_terminal_certificate_response(renewed)


@router.post(
    "/{certificate_id}/revoke",
    response_model=TerminalCertificateResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    dependencies=[Depends(verify_csrf_origin)],
)
def revoke_tenant_terminal_certificate(
    certificate_id: str,
    payload: RevokeTerminalCertificateRequest,
    principal: _TenantAdmin,
    commands: Annotated[TerminalCertificateCommandPort, Depends(get_terminal_certificate_commands)],
) -> TerminalCertificateResponse:
    """自法人の端末証明書を失効させる（法人管理者のみ）。"""
    revoked = commands.revoke_certificate(
        principal.user_id,
        certificate_id,
        to_revoke_terminal_certificate_input(payload),
    )
    return to_terminal_certificate_response(revoked)


@vendor_router.get(
    "",
    response_model=TerminalCertificateListResponse,
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
def list_vendor_terminal_certificates(
    principal: _VendorStaff,
    queries: Annotated[TerminalCertificateQueryPort, Depends(get_terminal_certificate_queries)],
    tenant_id: Annotated[str, Query(min_length=1)],
) -> TerminalCertificateListResponse:
    """指定法人の端末証明書一覧（失効済みを含む切替履歴）を返す。"""
    result = queries.list_certificates(principal.user_id, tenant_id)
    return to_terminal_certificate_list_response(result)


@vendor_router.get(
    "/{certificate_id}",
    response_model=TerminalCertificateResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
)
def get_vendor_terminal_certificate(
    certificate_id: str,
    principal: _VendorStaff,
    queries: Annotated[TerminalCertificateQueryPort, Depends(get_terminal_certificate_queries)],
) -> TerminalCertificateResponse:
    """端末証明書を1件取得する。"""
    return to_terminal_certificate_response(
        queries.get_certificate(principal.user_id, certificate_id)
    )


@vendor_router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=TerminalCertificateResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    dependencies=[Depends(verify_csrf_origin)],
)
def issue_vendor_terminal_certificate(
    payload: VendorIssueTerminalCertificateRequest,
    principal: _VendorStaff,
    commands: Annotated[TerminalCertificateCommandPort, Depends(get_terminal_certificate_commands)],
) -> TerminalCertificateResponse:
    """指定法人の端末証明書メタデータを台帳登録する。"""
    created = commands.issue_certificate(
        principal.user_id,
        to_issue_terminal_certificate_input(payload, payload.tenant_id),
    )
    return to_terminal_certificate_response(created)


@vendor_router.post(
    "/{certificate_id}/renew",
    status_code=status.HTTP_201_CREATED,
    response_model=TerminalCertificateResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    dependencies=[Depends(verify_csrf_origin)],
)
def renew_vendor_terminal_certificate(
    certificate_id: str,
    payload: RenewTerminalCertificateRequest,
    principal: _VendorStaff,
    commands: Annotated[TerminalCertificateCommandPort, Depends(get_terminal_certificate_commands)],
) -> TerminalCertificateResponse:
    """端末証明書を更新切替する。"""
    renewed = commands.renew_certificate(
        principal.user_id,
        certificate_id,
        to_renew_terminal_certificate_input(payload),
    )
    return to_terminal_certificate_response(renewed)


@vendor_router.post(
    "/{certificate_id}/revoke",
    response_model=TerminalCertificateResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    dependencies=[Depends(verify_csrf_origin)],
)
def revoke_vendor_terminal_certificate(
    certificate_id: str,
    payload: RevokeTerminalCertificateRequest,
    principal: _VendorStaff,
    commands: Annotated[TerminalCertificateCommandPort, Depends(get_terminal_certificate_commands)],
) -> TerminalCertificateResponse:
    """端末証明書を失効させる。"""
    revoked = commands.revoke_certificate(
        principal.user_id,
        certificate_id,
        to_revoke_terminal_certificate_input(payload),
    )
    return to_terminal_certificate_response(revoked)
