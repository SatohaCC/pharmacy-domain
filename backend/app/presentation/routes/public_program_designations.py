"""法人管理者・店舗管理者・ベンダー向け公費指定 API。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, status
from pydantic import AwareDatetime

from app.application.auth.contracts import AuthPrincipal
from app.application.foundation.errors import ApplicationAuthorizationError
from app.application.store.contracts import (
    PublicProgramDesignationCommandPort,
    PublicProgramDesignationQueryPort,
)
from app.presentation.dependencies import (
    get_public_program_designation_commands,
    get_public_program_designation_queries,
    require_role,
    require_tenant_user,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.public_program_designations import (
    KIND_PATTERN,
    PublicProgramDesignationListResponse,
    PublicProgramDesignationResponse,
    RegisterPublicProgramDesignationRequest,
    UpdatePublicProgramDesignationRequest,
)
from app.presentation.mappers.public_program_designations import (
    to_designation_list_response,
    to_designation_response,
    to_kind_value,
    to_register_input,
    to_update_input,
)


def _commands(request: Request) -> PublicProgramDesignationCommandPort:
    return get_public_program_designation_commands(request)


def _queries(request: Request) -> PublicProgramDesignationQueryPort:
    return get_public_program_designation_queries(request)


def _tenant(principal: AuthPrincipal) -> str:
    if principal.tenant_id is None:
        raise ApplicationAuthorizationError("所属法人が必要です。")
    return principal.tenant_id


_Commands = Annotated[PublicProgramDesignationCommandPort, Depends(_commands)]
_Queries = Annotated[PublicProgramDesignationQueryPort, Depends(_queries)]
_Admin = Annotated[AuthPrincipal, Depends(require_role("tenant_admin", scope_type="tenant"))]
_TenantUser = Annotated[AuthPrincipal, Depends(require_tenant_user)]
_Vendor = Annotated[AuthPrincipal, Depends(require_vendor_user)]
_StoreId = Annotated[str, Path(pattern=r"[^\s/]+")]
_KindQuery = Annotated[str | None, Query(pattern=KIND_PATTERN)]

router = APIRouter(
    prefix="/api/tenant/stores/{store_id}/public-program-designations",
    tags=["public-program-designations"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)

vendor_router = APIRouter(
    prefix="/api/vendor/stores/{store_id}/public-program-designations",
    tags=["vendor-public-program-designations"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@router.post(
    "",
    response_model=PublicProgramDesignationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def register_designation(
    store_id: _StoreId,
    body: RegisterPublicProgramDesignationRequest,
    actor: _Admin,
    service: _Commands,
) -> PublicProgramDesignationResponse:
    """法人管理者が店舗の公費指定を制度別に登録する。"""
    return to_designation_response(
        service.register_public_program_designation(
            store_id,
            to_register_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@router.post(
    "/store-admin",
    response_model=PublicProgramDesignationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def register_designation_as_store_admin(
    store_id: _StoreId,
    body: RegisterPublicProgramDesignationRequest,
    actor: _TenantUser,
    service: _Commands,
) -> PublicProgramDesignationResponse:
    """担当店舗の店舗管理者が店舗の公費指定を制度別に登録する。"""
    return to_designation_response(
        service.register_public_program_designation(
            store_id,
            to_register_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


def _update(
    service: PublicProgramDesignationCommandPort,
    actor: AuthPrincipal,
    scope_type: str,
    tenant_id: str | None,
    store_id: str,
    designation_id: str,
    body: UpdatePublicProgramDesignationRequest,
) -> PublicProgramDesignationResponse:
    """公費指定の改訂を追記する。"""
    return to_designation_response(
        service.update_public_program_designation(
            store_id,
            designation_id,
            to_update_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type=scope_type,
            tenant_id=tenant_id,
        )
    )


@router.patch(
    "/{designation_id}",
    response_model=PublicProgramDesignationResponse,
    responses={409: {"model": ErrorResponse}},
    dependencies=[Depends(verify_csrf_origin)],
)
def update_designation(
    store_id: _StoreId,
    designation_id: str,
    body: UpdatePublicProgramDesignationRequest,
    actor: _Admin,
    service: _Commands,
) -> PublicProgramDesignationResponse:
    """法人管理者が店舗の公費指定を改訂する。"""
    return _update(service, actor, "tenant", _tenant(actor), store_id, designation_id, body)


@router.patch(
    "/store-admin/{designation_id}",
    response_model=PublicProgramDesignationResponse,
    responses={409: {"model": ErrorResponse}},
    dependencies=[Depends(verify_csrf_origin)],
)
def update_designation_as_store_admin(
    store_id: _StoreId,
    designation_id: str,
    body: UpdatePublicProgramDesignationRequest,
    actor: _TenantUser,
    service: _Commands,
) -> PublicProgramDesignationResponse:
    """担当店舗の店舗管理者が店舗の公費指定を改訂する。"""
    return _update(service, actor, "tenant", _tenant(actor), store_id, designation_id, body)


@router.get("", response_model=PublicProgramDesignationListResponse)
def list_designations(
    store_id: _StoreId,
    actor: _TenantUser,
    queries: _Queries,
    as_of: date | None = None,
    kind: _KindQuery = None,
    recorded_as_of: AwareDatetime | None = None,
) -> PublicProgramDesignationListResponse:
    """基準日を指定すると制度別に有効な確認済み指定を返す。"""
    return to_designation_list_response(
        queries.list_public_program_designations(
            store_id,
            as_of=as_of,
            kind=to_kind_value(kind),
            recorded_as_of=recorded_as_of,
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@router.get("/{designation_id}", response_model=PublicProgramDesignationResponse)
def get_designation(
    store_id: _StoreId, designation_id: str, actor: _TenantUser, queries: _Queries
) -> PublicProgramDesignationResponse:
    """法人管理者・店舗管理者・閲覧者が公費指定1件の最新改訂を参照する。"""
    return to_designation_response(
        queries.get_public_program_designation(
            store_id,
            designation_id,
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@vendor_router.post(
    "",
    response_model=PublicProgramDesignationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def register_designation_as_vendor(
    store_id: _StoreId,
    body: RegisterPublicProgramDesignationRequest,
    actor: _Vendor,
    service: _Commands,
) -> PublicProgramDesignationResponse:
    """ベンダースタッフが店舗の公費指定を制度別に登録する。"""
    return to_designation_response(
        service.register_public_program_designation(
            store_id,
            to_register_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.patch(
    "/{designation_id}",
    response_model=PublicProgramDesignationResponse,
    responses={409: {"model": ErrorResponse}},
    dependencies=[Depends(verify_csrf_origin)],
)
def update_designation_as_vendor(
    store_id: _StoreId,
    designation_id: str,
    body: UpdatePublicProgramDesignationRequest,
    actor: _Vendor,
    service: _Commands,
) -> PublicProgramDesignationResponse:
    """ベンダースタッフが店舗の公費指定を改訂する。"""
    return _update(service, actor, "vendor", None, store_id, designation_id, body)


@vendor_router.get("", response_model=PublicProgramDesignationListResponse)
def list_designations_as_vendor(
    store_id: _StoreId,
    actor: _Vendor,
    queries: _Queries,
    as_of: date | None = None,
    kind: _KindQuery = None,
    recorded_as_of: AwareDatetime | None = None,
) -> PublicProgramDesignationListResponse:
    """ベンダーが店舗の公費指定を参照する。基準日で有効な指定に絞れる。"""
    return to_designation_list_response(
        queries.list_public_program_designations(
            store_id,
            as_of=as_of,
            kind=to_kind_value(kind),
            recorded_as_of=recorded_as_of,
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.get("/{designation_id}", response_model=PublicProgramDesignationResponse)
def get_designation_as_vendor(
    store_id: _StoreId, designation_id: str, actor: _Vendor, queries: _Queries
) -> PublicProgramDesignationResponse:
    """ベンダーが公費指定1件の最新改訂を参照する。"""
    return to_designation_response(
        queries.get_public_program_designation(
            store_id,
            designation_id,
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )
