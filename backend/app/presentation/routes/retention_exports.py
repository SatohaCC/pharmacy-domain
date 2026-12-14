"""法定保存データ出力・保管管理（承認→出力→引渡し→受領→復元確認）API。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.application.auth.contracts import AuthPrincipal
from app.application.corporate.contracts import (
    RetentionExportCommandPort,
    RetentionExportQueryPort,
)
from app.application.foundation.errors import ApplicationAuthorizationError
from app.presentation.dependencies import (
    get_retention_export_commands,
    get_retention_export_queries,
    require_role,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.retention_exports import (
    RetentionExportApproveRequest,
    RetentionExportCreateRequest,
    RetentionExportHandoverRequest,
    RetentionExportListResponse,
    RetentionExportOutputRequest,
    RetentionExportReceiveRequest,
    RetentionExportResponse,
    RetentionExportRestoreRequest,
)
from app.presentation.mappers.retention_exports import (
    to_approve_input,
    to_create_input,
    to_export_input,
    to_handover_input,
    to_list_exports_query,
    to_receive_input,
    to_restore_input,
    to_retention_export_list_response,
    to_retention_export_response,
)

_Commands = Annotated[RetentionExportCommandPort, Depends(get_retention_export_commands)]
_Queries = Annotated[RetentionExportQueryPort, Depends(get_retention_export_queries)]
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


vendor_router = APIRouter(prefix="/api/vendor/retention-exports", tags=["retention-exports"])


@vendor_router.post(
    "",
    response_model=RetentionExportResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def create_vendor_export(
    body: RetentionExportCreateRequest, actor: _VendorAdmin, commands: _Commands
) -> RetentionExportResponse:
    """ベンダー管理者が法定保存出力の準備状態を作成する。"""
    return to_retention_export_response(
        commands.create_export(
            to_create_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.get(
    "",
    response_model=RetentionExportListResponse,
    responses={422: {"model": ErrorResponse}},
)
def list_vendor_exports(
    actor: _Vendor,
    queries: _Queries,
    corporation_id: str | None = None,
    export_status: Annotated[str | None, Query(alias="status")] = None,
) -> RetentionExportListResponse:
    """ベンダーが法定保存出力の履歴を取得する。"""
    return to_retention_export_list_response(
        queries.list_exports(
            to_list_exports_query(corporation_id=corporation_id, status=export_status),
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.get(
    "/{export_id}",
    response_model=RetentionExportResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def get_vendor_export(export_id: str, actor: _Vendor, queries: _Queries) -> RetentionExportResponse:
    """ベンダーが法定保存出力1件を取得する。"""
    return to_retention_export_response(
        queries.get_export(export_id, scope_type="vendor", tenant_id=None)
    )


@vendor_router.post(
    "/{export_id}/approve",
    response_model=RetentionExportResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def approve_vendor_export(
    export_id: str,
    body: RetentionExportApproveRequest,
    actor: _VendorAdmin,
    commands: _Commands,
) -> RetentionExportResponse:
    """ベンダー管理者が法定保存出力を承認する。"""
    return to_retention_export_response(
        commands.approve_export(
            export_id,
            to_approve_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.post(
    "/{export_id}/export",
    response_model=RetentionExportResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def export_vendor_output(
    export_id: str,
    body: RetentionExportOutputRequest,
    actor: _VendorAdmin,
    commands: _Commands,
) -> RetentionExportResponse:
    """ベンダー管理者が承認済みの法定保存データを出力する。"""
    return to_retention_export_response(
        commands.export_output(
            export_id,
            to_export_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.post(
    "/{export_id}/handover",
    response_model=RetentionExportResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def hand_over_vendor_output(
    export_id: str,
    body: RetentionExportHandoverRequest,
    actor: _VendorAdmin,
    commands: _Commands,
) -> RetentionExportResponse:
    """ベンダー管理者が出力済みデータを保管担当者へ引き渡す。"""
    return to_retention_export_response(
        commands.hand_over_output(
            export_id,
            to_handover_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.post(
    "/{export_id}/receive",
    response_model=RetentionExportResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def receive_vendor_output(
    export_id: str,
    body: RetentionExportReceiveRequest,
    actor: _VendorAdmin,
    commands: _Commands,
) -> RetentionExportResponse:
    """ベンダー管理者が保管担当者の受領を記録する。"""
    return to_retention_export_response(
        commands.receive_output(
            export_id,
            to_receive_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.post(
    "/{export_id}/restore",
    response_model=RetentionExportResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def confirm_vendor_restore(
    export_id: str,
    body: RetentionExportRestoreRequest,
    actor: _VendorAdmin,
    commands: _Commands,
) -> RetentionExportResponse:
    """ベンダー管理者が復元確認を記録する。"""
    return to_retention_export_response(
        commands.confirm_restore(
            export_id,
            to_restore_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


tenant_router = APIRouter(prefix="/api/tenant/retention-exports", tags=["retention-exports"])


@tenant_router.post(
    "",
    response_model=RetentionExportResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def create_tenant_export(
    body: RetentionExportCreateRequest, actor: _TenantAdmin, commands: _Commands
) -> RetentionExportResponse:
    """当事者法人の管理者が法定保存出力の準備状態を作成する。"""
    return to_retention_export_response(
        commands.create_export(
            to_create_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@tenant_router.get(
    "",
    response_model=RetentionExportListResponse,
    responses={422: {"model": ErrorResponse}},
)
def list_tenant_exports(
    actor: _TenantReader,
    queries: _Queries,
    export_status: Annotated[str | None, Query(alias="status")] = None,
) -> RetentionExportListResponse:
    """当事者法人の管理者が自法人の出力履歴を取得する。"""
    return to_retention_export_list_response(
        queries.list_exports(
            to_list_exports_query(status=export_status),
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@tenant_router.get(
    "/{export_id}",
    response_model=RetentionExportResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def get_tenant_export(
    export_id: str, actor: _TenantReader, queries: _Queries
) -> RetentionExportResponse:
    """当事者法人の管理者が出力1件を取得する。"""
    return to_retention_export_response(
        queries.get_export(export_id, scope_type="tenant", tenant_id=_tenant(actor))
    )


@tenant_router.post(
    "/{export_id}/approve",
    response_model=RetentionExportResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def approve_tenant_export(
    export_id: str,
    body: RetentionExportApproveRequest,
    actor: _TenantAdmin,
    commands: _Commands,
) -> RetentionExportResponse:
    """当事者法人の管理者が法定保存出力を承認する。"""
    return to_retention_export_response(
        commands.approve_export(
            export_id,
            to_approve_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@tenant_router.post(
    "/{export_id}/export",
    response_model=RetentionExportResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def export_tenant_output(
    export_id: str,
    body: RetentionExportOutputRequest,
    actor: _TenantAdmin,
    commands: _Commands,
) -> RetentionExportResponse:
    """当事者法人の管理者が承認済みの法定保存データを出力する。"""
    return to_retention_export_response(
        commands.export_output(
            export_id,
            to_export_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@tenant_router.post(
    "/{export_id}/handover",
    response_model=RetentionExportResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def hand_over_tenant_output(
    export_id: str,
    body: RetentionExportHandoverRequest,
    actor: _TenantAdmin,
    commands: _Commands,
) -> RetentionExportResponse:
    """当事者法人の管理者が出力済みデータを保管担当者へ引き渡す。"""
    return to_retention_export_response(
        commands.hand_over_output(
            export_id,
            to_handover_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@tenant_router.post(
    "/{export_id}/receive",
    response_model=RetentionExportResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def receive_tenant_output(
    export_id: str,
    body: RetentionExportReceiveRequest,
    actor: _TenantAdmin,
    commands: _Commands,
) -> RetentionExportResponse:
    """当事者法人の管理者が保管担当者の受領を記録する。"""
    return to_retention_export_response(
        commands.receive_output(
            export_id,
            to_receive_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@tenant_router.post(
    "/{export_id}/restore",
    response_model=RetentionExportResponse,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def confirm_tenant_restore(
    export_id: str,
    body: RetentionExportRestoreRequest,
    actor: _TenantAdmin,
    commands: _Commands,
) -> RetentionExportResponse:
    """当事者法人の管理者が復元確認を記録する。"""
    return to_retention_export_response(
        commands.confirm_restore(
            export_id,
            to_restore_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )
