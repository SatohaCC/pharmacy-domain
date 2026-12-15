"""法人管理者・店舗管理者向け薬剤師異動届出 API。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from app.application.auth.contracts import AuthPrincipal
from app.application.staff.contracts import (
    PharmacistMovementKindLiteral,
    PharmacistNoticeCommandPort,
    PharmacistNoticeQueryPort,
    PharmacistNoticeRecipientKindLiteral,
    PharmacistNoticeStatusLiteral,
)
from app.presentation.dependencies import (
    get_pharmacist_notice_commands,
    get_pharmacist_notice_queries,
    require_role,
    require_tenant_user,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.staff_regulatory_notices import (
    DraftPharmacistNoticeRequest,
    PharmacistNoticeListResponse,
    PharmacistNoticeResponse,
    ReturnPharmacistNoticeRequest,
    SubmitPharmacistNoticeRequest,
)
from app.presentation.mappers.staff_regulatory_notices import (
    to_draft_input,
    to_notice_list_query,
    to_notice_list_response,
    to_notice_response,
    to_return_input,
    to_submit_input,
)


def _service(request: Request) -> PharmacistNoticeCommandPort:
    return get_pharmacist_notice_commands(request)


def _queries(request: Request) -> PharmacistNoticeQueryPort:
    return get_pharmacist_notice_queries(request)


def _tenant(principal: AuthPrincipal) -> str:
    if principal.tenant_id is None:
        from app.application.foundation.errors import ApplicationAuthorizationError

        raise ApplicationAuthorizationError("所属法人が必要です。")
    return principal.tenant_id


_Service = Annotated[PharmacistNoticeCommandPort, Depends(_service)]
_Queries = Annotated[PharmacistNoticeQueryPort, Depends(_queries)]
_Admin = Annotated[AuthPrincipal, Depends(require_role("tenant_admin", scope_type="tenant"))]
_TenantUser = Annotated[AuthPrincipal, Depends(require_tenant_user)]
_Vendor = Annotated[AuthPrincipal, Depends(require_vendor_user)]

router = APIRouter(
    prefix="/api/tenant/pharmacist-notices",
    tags=["pharmacist-notices"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)

vendor_router = APIRouter(
    prefix="/api/vendor/pharmacist-notices",
    tags=["vendor-pharmacist-notices"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 422)},
)


@router.post(
    "/drafts",
    response_model=PharmacistNoticeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def draft_notice(
    body: DraftPharmacistNoticeRequest, actor: _Admin, service: _Service
) -> PharmacistNoticeResponse:
    """法人管理者が薬剤師異動届出の下書きを作成する。"""
    return to_notice_response(
        service.draft_notice(
            to_draft_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@router.post(
    "/store-admin/drafts",
    response_model=PharmacistNoticeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def draft_notice_as_store_admin(
    body: DraftPharmacistNoticeRequest, actor: _TenantUser, service: _Service
) -> PharmacistNoticeResponse:
    """担当店舗の店舗管理者が薬剤師異動届出の下書きを作成する。"""
    return to_notice_response(
        service.draft_notice(
            to_draft_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


def _transition(
    service: _Service,
    actor: AuthPrincipal,
    notice_id: str,
    action: str,
    body: SubmitPharmacistNoticeRequest | ReturnPharmacistNoticeRequest | None,
) -> PharmacistNoticeResponse:
    """届出の状態遷移を実行する。"""
    tenant_id = _tenant(actor)
    if action == "submit":
        assert isinstance(body, SubmitPharmacistNoticeRequest)  # noqa: S101 - 提出時のみ参照する
        item = service.submit_notice(
            notice_id,
            to_submit_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=tenant_id,
        )
    elif action == "accept":
        item = service.accept_notice(
            notice_id,
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=tenant_id,
        )
    else:
        assert isinstance(body, ReturnPharmacistNoticeRequest)  # noqa: S101 - 差戻し時のみ参照する
        item = service.return_notice(
            notice_id,
            to_return_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=tenant_id,
        )
    return to_notice_response(item)


@router.post(
    "/{notice_id}/submit",
    response_model=PharmacistNoticeResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def submit_notice(
    notice_id: str, body: SubmitPharmacistNoticeRequest, actor: _Admin, service: _Service
) -> PharmacistNoticeResponse:
    """法人管理者が届出を提出し、提出控えを固定する。"""
    return _transition(service, actor, notice_id, "submit", body)


@router.post(
    "/store-admin/{notice_id}/submit",
    response_model=PharmacistNoticeResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def submit_notice_as_store_admin(
    notice_id: str, body: SubmitPharmacistNoticeRequest, actor: _TenantUser, service: _Service
) -> PharmacistNoticeResponse:
    """担当店舗の店舗管理者が届出を提出する。"""
    return _transition(service, actor, notice_id, "submit", body)


@router.post(
    "/{notice_id}/accept",
    response_model=PharmacistNoticeResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def accept_notice(notice_id: str, actor: _Admin, service: _Service) -> PharmacistNoticeResponse:
    """法人管理者が提出済みの届出を受理済みとして確定する。"""
    return _transition(service, actor, notice_id, "accept", None)


@router.post(
    "/store-admin/{notice_id}/accept",
    response_model=PharmacistNoticeResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def accept_notice_as_store_admin(
    notice_id: str, actor: _TenantUser, service: _Service
) -> PharmacistNoticeResponse:
    """担当店舗の店舗管理者が届出を受理済みとして確定する。"""
    return _transition(service, actor, notice_id, "accept", None)


@router.post(
    "/{notice_id}/return",
    response_model=PharmacistNoticeResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def return_notice(
    notice_id: str, body: ReturnPharmacistNoticeRequest, actor: _Admin, service: _Service
) -> PharmacistNoticeResponse:
    """法人管理者が提出済みの届出を差戻し、差戻し理由を記録する。"""
    return _transition(service, actor, notice_id, "return", body)


@router.post(
    "/store-admin/{notice_id}/return",
    response_model=PharmacistNoticeResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def return_notice_as_store_admin(
    notice_id: str, body: ReturnPharmacistNoticeRequest, actor: _TenantUser, service: _Service
) -> PharmacistNoticeResponse:
    """担当店舗の店舗管理者が届出を差戻す。"""
    return _transition(service, actor, notice_id, "return", body)


@router.get("", response_model=PharmacistNoticeListResponse)
def list_notices(
    actor: _TenantUser,
    queries: _Queries,
    store_id: str | None = None,
    staff_id: str | None = None,
    movement_kind: PharmacistMovementKindLiteral | None = None,
    recipient_kind: PharmacistNoticeRecipientKindLiteral | None = None,
    status: PharmacistNoticeStatusLiteral | None = None,
) -> PharmacistNoticeListResponse:
    """法人管理者・担当店舗の店舗管理者が薬剤師異動届出の履歴を参照する。"""
    return to_notice_list_response(
        queries.list_notices(
            to_notice_list_query(store_id, staff_id, movement_kind, recipient_kind, status),
            scope_type="tenant",
            tenant_id=_tenant(actor),
            actor_user_id=actor.user_id,
        )
    )


@router.get("/{notice_id}", response_model=PharmacistNoticeResponse)
def get_notice(notice_id: str, actor: _TenantUser, queries: _Queries) -> PharmacistNoticeResponse:
    """法人管理者・担当店舗の店舗管理者・閲覧者が薬剤師異動届出1件の最新改訂を参照する。"""
    return to_notice_response(
        queries.get_notice(
            notice_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
            actor_user_id=actor.user_id,
        )
    )


@vendor_router.get("", response_model=PharmacistNoticeListResponse)
def list_vendor_notices(
    actor: _Vendor,
    queries: _Queries,
    store_id: str | None = None,
    staff_id: str | None = None,
    movement_kind: PharmacistMovementKindLiteral | None = None,
    recipient_kind: PharmacistNoticeRecipientKindLiteral | None = None,
    status: PharmacistNoticeStatusLiteral | None = None,
) -> PharmacistNoticeListResponse:
    """ベンダーが薬剤師異動届出の履歴を参照する。"""
    return to_notice_list_response(
        queries.list_notices(
            to_notice_list_query(store_id, staff_id, movement_kind, recipient_kind, status),
            scope_type="vendor",
            tenant_id=None,
            actor_user_id=actor.user_id,
        )
    )


@vendor_router.get("/{notice_id}", response_model=PharmacistNoticeResponse)
def get_vendor_notice(
    notice_id: str, actor: _Vendor, queries: _Queries
) -> PharmacistNoticeResponse:
    """ベンダーが薬剤師異動届出1件の最新改訂を参照する。"""
    return to_notice_response(
        queries.get_notice(
            notice_id,
            scope_type="vendor",
            tenant_id=None,
            actor_user_id=actor.user_id,
        )
    )
