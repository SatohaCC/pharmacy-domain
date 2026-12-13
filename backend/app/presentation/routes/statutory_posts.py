"""法定・責任者ポスト（情報セキュリティ責任者等）管理 API。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.application.auth.contracts import AuthPrincipal
from app.application.staff.contracts import (
    AssignStatutoryPostInput,
    StatutoryPostAssignmentView,
    StatutoryPostPort,
    StatutoryPostTypeLiteral,
)
from app.presentation.dependencies import (
    require_tenant_user,
    require_vendor_admin,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.routes.staff import _Admin, _tenant, _Vendor


class AssignStatutoryPostRequest(BaseModel):
    """法定・責任者ポスト就任・交代リクエスト DTO。"""

    model_config = ConfigDict(extra="forbid")

    staff_id: str = Field(min_length=1)
    valid_from: date | None = None
    store_id: str | None = None


def _service(request: Request) -> StatutoryPostPort:
    service: StatutoryPostPort = request.app.state.statutory_post_service
    return service


_Service = Annotated[StatutoryPostPort, Depends(_service)]
_TenantUser = Annotated[AuthPrincipal, Depends(require_tenant_user)]
_VendorAdmin = Annotated[AuthPrincipal, Depends(require_vendor_admin)]

router = APIRouter(
    prefix="/api/tenant/statutory-posts",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)
vendor_router = APIRouter(
    prefix="/api/vendor/corporations/{corporation_id}/statutory-posts",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@vendor_router.get("")
def list_vendor_statutory_posts(
    corporation_id: str,
    actor: _Vendor,
    service: _Service,
    post_type: StatutoryPostTypeLiteral | None = None,
    include_history: bool = False,
) -> tuple[StatutoryPostAssignmentView, ...]:
    """ベンダーが対象法人の法定・責任者ポスト就任一覧を返す。"""
    return service.list_vendor_posts(
        actor.user_id,
        corporation_id,
        post_type=post_type,
        include_history=include_history,
    )


@vendor_router.get("/security-officer")
def get_vendor_security_officer(
    corporation_id: str,
    actor: _Vendor,
    service: _Service,
) -> StatutoryPostAssignmentView | None:
    """ベンダーが対象法人の現在の情報セキュリティ責任者を照会する。"""
    return service.get_vendor_security_officer(actor.user_id, corporation_id)


@vendor_router.put("/{post_type}", dependencies=[Depends(verify_csrf_origin)])
def assign_vendor_statutory_post(
    corporation_id: str,
    post_type: StatutoryPostTypeLiteral,
    body: AssignStatutoryPostRequest,
    actor: _VendorAdmin,
    service: _Service,
) -> StatutoryPostAssignmentView:
    """ベンダーが対象法人の法定・責任者ポストを設定または交代する。"""
    return service.assign_vendor_post(
        actor.user_id,
        corporation_id,
        post_type,
        AssignStatutoryPostInput(
            staff_id=body.staff_id,
            valid_from=body.valid_from,
            store_id=body.store_id,
        ),
    )


@vendor_router.delete(
    "/{post_type}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_csrf_origin)],
)
def clear_vendor_statutory_post(
    corporation_id: str,
    post_type: StatutoryPostTypeLiteral,
    actor: _VendorAdmin,
    service: _Service,
    store_id: str | None = None,
) -> None:
    """ベンダーが対象法人の法定・責任者ポストの就任を解除する。"""
    service.clear_vendor_post(actor.user_id, corporation_id, post_type, store_id=store_id)


@router.get("")
def list_statutory_posts(
    actor: _TenantUser,
    service: _Service,
    post_type: StatutoryPostTypeLiteral | None = None,
    include_history: bool = False,
) -> tuple[StatutoryPostAssignmentView, ...]:
    """自法人の法定・責任者ポスト就任一覧を返す。"""
    return service.list_posts(
        actor.user_id,
        _tenant(actor),
        post_type=post_type,
        include_history=include_history,
    )


@router.get("/security-officer")
def get_security_officer(
    actor: _TenantUser,
    service: _Service,
) -> StatutoryPostAssignmentView | None:
    """現在の情報セキュリティ責任者（未設定時は null）を返す。"""
    return service.get_security_officer(actor.user_id, _tenant(actor))


@router.put("/{post_type}", dependencies=[Depends(verify_csrf_origin)])
def assign_statutory_post(
    post_type: StatutoryPostTypeLiteral,
    body: AssignStatutoryPostRequest,
    actor: _Admin,
    service: _Service,
) -> StatutoryPostAssignmentView:
    """法人管理者が法定・責任者ポストを設定または交代する。"""
    return service.assign_post(
        actor.user_id,
        _tenant(actor),
        post_type,
        AssignStatutoryPostInput(
            staff_id=body.staff_id,
            valid_from=body.valid_from,
            store_id=body.store_id,
        ),
    )


@router.delete(
    "/{post_type}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_csrf_origin)],
)
def clear_statutory_post(
    post_type: StatutoryPostTypeLiteral,
    actor: _Admin,
    service: _Service,
    store_id: str | None = None,
) -> None:
    """法人管理者が法定・責任者ポストの就任を解除する。"""
    service.clear_post(actor.user_id, _tenant(actor), post_type, store_id=store_id)
