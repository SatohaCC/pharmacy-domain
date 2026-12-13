"""データ承継の下書き・承認・実行・照合 API。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.application.auth.contracts import AuthPrincipal
from app.application.corporate.contracts import (
    DataSuccessionCommandPort,
    DataSuccessionQueryPort,
)
from app.application.foundation.errors import ApplicationAuthorizationError
from app.presentation.dependencies import (
    get_data_succession_commands,
    get_data_succession_queries,
    require_role,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.data_successions import (
    SuccessionApproveRequest,
    SuccessionCopyRequest,
    SuccessionExecuteRequest,
    SuccessionInitiateRequest,
    SuccessionListResponse,
    SuccessionResponse,
    SuccessionRetroactiveCheckResponse,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.mappers.data_successions import (
    to_approve_input,
    to_copy_input,
    to_execute_input,
    to_initiate_input,
    to_list_successions_query,
    to_retroactive_check_response,
    to_succession_list_response,
    to_succession_response,
)

_Commands = Annotated[DataSuccessionCommandPort, Depends(get_data_succession_commands)]
_Queries = Annotated[DataSuccessionQueryPort, Depends(get_data_succession_queries)]
_Vendor = Annotated[AuthPrincipal, Depends(require_vendor_user)]
_VendorAdmin = Annotated[AuthPrincipal, Depends(require_role("vendor_admin", scope_type="vendor"))]
_TenantAdmin = Annotated[AuthPrincipal, Depends(require_role("tenant_admin", scope_type="tenant"))]
_TenantReader = Annotated[
    AuthPrincipal,
    Depends(require_role("tenant_admin", scope_type="tenant")),
]


def _tenant(principal: AuthPrincipal) -> str:
    if principal.tenant_id is None:
        raise ApplicationAuthorizationError("所属法人が必要です。")
    return principal.tenant_id


vendor_router = APIRouter(prefix="/api/vendor/data-successions", tags=["data-successions"])


@vendor_router.post(
    "",
    response_model=SuccessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def initiate_vendor_succession(
    body: SuccessionInitiateRequest, actor: _VendorAdmin, commands: _Commands
) -> SuccessionResponse:
    """ベンダー管理者がデータ承継の下書きを作成する。"""
    return to_succession_response(
        commands.initiate_succession(
            to_initiate_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.get(
    "",
    response_model=SuccessionListResponse,
    responses={422: {"model": ErrorResponse}},
)
def list_vendor_successions(
    actor: _Vendor,
    queries: _Queries,
    corporation_id: str | None = None,
    succession_status: Annotated[str | None, Query(alias="status")] = None,
) -> SuccessionListResponse:
    """ベンダーが承継履歴を取得する。"""
    return to_succession_list_response(
        queries.list_successions(
            to_list_successions_query(corporation_id=corporation_id, status=succession_status),
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.get(
    "/{succession_id}",
    response_model=SuccessionResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def get_vendor_succession(
    succession_id: str, actor: _Vendor, queries: _Queries
) -> SuccessionResponse:
    """ベンダーが承継1件を取得する。"""
    return to_succession_response(
        queries.get_succession(succession_id, scope_type="vendor", tenant_id=None)
    )


@vendor_router.post(
    "/{succession_id}/approve",
    response_model=SuccessionResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def approve_vendor_succession(
    succession_id: str,
    body: SuccessionApproveRequest,
    actor: _VendorAdmin,
    commands: _Commands,
) -> SuccessionResponse:
    """ベンダー管理者が承継を承認する。"""
    return to_succession_response(
        commands.approve_succession(
            succession_id,
            to_approve_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.post(
    "/{succession_id}/execute",
    response_model=SuccessionResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def execute_vendor_succession(
    succession_id: str,
    body: SuccessionExecuteRequest,
    actor: _VendorAdmin,
    commands: _Commands,
) -> SuccessionResponse:
    """ベンダー管理者が承継を実行する。同じ冪等キーでの再試行は同一結果を返す。"""
    return to_succession_response(
        commands.execute_succession(
            succession_id,
            to_execute_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.post(
    "/{succession_id}/copies",
    response_model=SuccessionResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def record_vendor_copy(
    succession_id: str,
    body: SuccessionCopyRequest,
    actor: _VendorAdmin,
    commands: _Commands,
) -> SuccessionResponse:
    """ベンダー管理者が店舗単位のコピー結果を記録する。"""
    return to_succession_response(
        commands.record_store_copy(
            succession_id,
            to_copy_input(body),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.get(
    "/{succession_id}/retroactive-check",
    response_model=SuccessionRetroactiveCheckResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def check_vendor_retroactive(
    succession_id: str,
    record_date: date,
    actor: _Vendor,
    queries: _Queries,
    confirmed: bool = True,
) -> SuccessionRetroactiveCheckResponse:
    """ベンダーが遡及修正の可否を照会する。拒否対象は 422 を返す。"""
    queries.check_retroactive_modification(
        succession_id,
        record_date=record_date,
        confirmed=confirmed,
        scope_type="vendor",
        tenant_id=None,
    )
    return to_retroactive_check_response(True)


tenant_router = APIRouter(prefix="/api/tenant/data-successions", tags=["data-successions"])


@tenant_router.post(
    "",
    response_model=SuccessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def initiate_tenant_succession(
    body: SuccessionInitiateRequest, actor: _TenantAdmin, commands: _Commands
) -> SuccessionResponse:
    """当事者法人の管理者が承継の下書きを作成する。"""
    return to_succession_response(
        commands.initiate_succession(
            to_initiate_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@tenant_router.get(
    "",
    response_model=SuccessionListResponse,
    responses={422: {"model": ErrorResponse}},
)
def list_tenant_successions(
    actor: _TenantReader,
    queries: _Queries,
    succession_status: Annotated[str | None, Query(alias="status")] = None,
) -> SuccessionListResponse:
    """当事者法人の管理者が自法人の承継履歴を取得する。"""
    return to_succession_list_response(
        queries.list_successions(
            to_list_successions_query(status=succession_status),
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@tenant_router.get(
    "/{succession_id}",
    response_model=SuccessionResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def get_tenant_succession(
    succession_id: str, actor: _TenantReader, queries: _Queries
) -> SuccessionResponse:
    """当事者法人の管理者が承継1件を取得する。"""
    return to_succession_response(
        queries.get_succession(succession_id, scope_type="tenant", tenant_id=_tenant(actor))
    )


@tenant_router.post(
    "/{succession_id}/approve",
    response_model=SuccessionResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def approve_tenant_succession(
    succession_id: str,
    body: SuccessionApproveRequest,
    actor: _TenantAdmin,
    commands: _Commands,
) -> SuccessionResponse:
    """当事者法人の管理者が承継を承認する。"""
    return to_succession_response(
        commands.approve_succession(
            succession_id,
            to_approve_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@tenant_router.post(
    "/{succession_id}/execute",
    response_model=SuccessionResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def execute_tenant_succession(
    succession_id: str,
    body: SuccessionExecuteRequest,
    actor: _TenantAdmin,
    commands: _Commands,
) -> SuccessionResponse:
    """当事者法人の管理者が承継を実行する。"""
    return to_succession_response(
        commands.execute_succession(
            succession_id,
            to_execute_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@tenant_router.post(
    "/{succession_id}/copies",
    response_model=SuccessionResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def record_tenant_copy(
    succession_id: str,
    body: SuccessionCopyRequest,
    actor: _TenantAdmin,
    commands: _Commands,
) -> SuccessionResponse:
    """当事者法人の管理者が店舗単位のコピー結果を記録する。"""
    return to_succession_response(
        commands.record_store_copy(
            succession_id,
            to_copy_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@tenant_router.get(
    "/{succession_id}/retroactive-check",
    response_model=SuccessionRetroactiveCheckResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def check_tenant_retroactive(
    succession_id: str,
    record_date: date,
    actor: _TenantReader,
    queries: _Queries,
    confirmed: bool = True,
) -> SuccessionRetroactiveCheckResponse:
    """当事者法人の管理者が遡及修正の可否を照会する。"""
    queries.check_retroactive_modification(
        succession_id,
        record_date=record_date,
        confirmed=confirmed,
        scope_type="tenant",
        tenant_id=_tenant(actor),
    )
    return to_retroactive_check_response(True)
