"""法人管理者・店舗管理者・ベンダー向け定期行政報告・医療安全点検 API。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from app.application.auth.contracts import AuthPrincipal
from app.application.facility_compliance.contracts import (
    PeriodicReportCommandPort,
    PeriodicReportQueryPort,
)
from app.presentation.dependencies import (
    get_periodic_report_commands,
    get_periodic_report_queries,
    require_any_role,
    require_role,
    require_tenant_user,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.periodic_reports import (
    DraftPeriodicReportRequest,
    MedicalSafetyInspectionListResponse,
    MedicalSafetyInspectionResponse,
    PeriodicReportListResponse,
    PeriodicReportResponse,
    RecordInspectionRequest,
    ReturnPeriodicReportRequest,
    SubmitPeriodicReportRequest,
)
from app.presentation.mappers.periodic_reports import (
    to_draft_input,
    to_inspection_list_response,
    to_inspection_response,
    to_record_inspection_input,
    to_report_list_query,
    to_report_list_response,
    to_report_response,
    to_return_input,
    to_submit_input,
)


def _service(request: Request) -> PeriodicReportCommandPort:
    return get_periodic_report_commands(request)


def _queries(request: Request) -> PeriodicReportQueryPort:
    return get_periodic_report_queries(request)


def _tenant(principal: AuthPrincipal) -> str:
    if principal.tenant_id is None:
        from app.application.foundation.errors import ApplicationAuthorizationError

        raise ApplicationAuthorizationError("所属法人が必要です。")
    return principal.tenant_id


_Service = Annotated[PeriodicReportCommandPort, Depends(_service)]
_Queries = Annotated[PeriodicReportQueryPort, Depends(_queries)]
_Admin = Annotated[AuthPrincipal, Depends(require_role("tenant_admin", scope_type="tenant"))]
_TenantUser = Annotated[AuthPrincipal, Depends(require_tenant_user)]
_AdminOrViewer = Annotated[
    AuthPrincipal,
    Depends(require_any_role("tenant_admin", "tenant_viewer", scope_type="tenant")),
]
_Vendor = Annotated[AuthPrincipal, Depends(require_vendor_user)]

router = APIRouter(
    prefix="/api/tenant/periodic-reports",
    tags=["periodic-reports"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)
vendor_router = APIRouter(
    prefix="/api/vendor/periodic-reports",
    tags=["periodic-reports"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 422)},
)


@router.post(
    "/reports/drafts",
    response_model=PeriodicReportResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def draft_report(
    body: DraftPeriodicReportRequest, actor: _Admin, service: _Service
) -> PeriodicReportResponse:
    """法人管理者が定期行政報告の下書きを作成する。"""
    return to_report_response(
        service.draft_report(
            to_draft_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@router.post(
    "/store-admin/reports/drafts",
    response_model=PeriodicReportResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def draft_report_as_store_admin(
    body: DraftPeriodicReportRequest, actor: _TenantUser, service: _Service
) -> PeriodicReportResponse:
    """担当店舗の店舗管理者が定期行政報告の下書きを作成する。"""
    return to_report_response(
        service.draft_report(
            to_draft_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


def _transition(
    service: _Service,
    actor: AuthPrincipal,
    report_id: str,
    action: str,
    body: SubmitPeriodicReportRequest | ReturnPeriodicReportRequest | None,
) -> PeriodicReportResponse:
    """報告の状態遷移を実行する。"""
    tenant_id = _tenant(actor)
    if action == "submit":
        assert isinstance(body, SubmitPeriodicReportRequest)  # noqa: S101 - 提出時のみ参照する
        item = service.submit_report(
            report_id,
            to_submit_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=tenant_id,
        )
    elif action == "accept":
        item = service.accept_report(
            report_id,
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=tenant_id,
        )
    else:
        assert isinstance(body, ReturnPeriodicReportRequest)  # noqa: S101 - 差戻し時のみ参照する
        item = service.return_report(
            report_id,
            to_return_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=tenant_id,
        )
    return to_report_response(item)


@router.post(
    "/reports/{report_id}/submit",
    response_model=PeriodicReportResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def submit_report(
    report_id: str, body: SubmitPeriodicReportRequest, actor: _Admin, service: _Service
) -> PeriodicReportResponse:
    """法人管理者が報告を提出し、提出控えを固定する。"""
    return _transition(service, actor, report_id, "submit", body)


@router.post(
    "/store-admin/reports/{report_id}/submit",
    response_model=PeriodicReportResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def submit_report_as_store_admin(
    report_id: str, body: SubmitPeriodicReportRequest, actor: _TenantUser, service: _Service
) -> PeriodicReportResponse:
    """担当店舗の店舗管理者が報告を提出する。"""
    return _transition(service, actor, report_id, "submit", body)


@router.post(
    "/reports/{report_id}/accept",
    response_model=PeriodicReportResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def accept_report(report_id: str, actor: _Admin, service: _Service) -> PeriodicReportResponse:
    """法人管理者が提出済みの報告を受理済みとして確定する。"""
    return _transition(service, actor, report_id, "accept", None)


@router.post(
    "/store-admin/reports/{report_id}/accept",
    response_model=PeriodicReportResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def accept_report_as_store_admin(
    report_id: str, actor: _TenantUser, service: _Service
) -> PeriodicReportResponse:
    """担当店舗の店舗管理者が報告を受理済みとして確定する。"""
    return _transition(service, actor, report_id, "accept", None)


@router.post(
    "/reports/{report_id}/return",
    response_model=PeriodicReportResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def return_report(
    report_id: str, body: ReturnPeriodicReportRequest, actor: _Admin, service: _Service
) -> PeriodicReportResponse:
    """法人管理者が提出済みの報告を差戻し、差戻し理由を記録する。"""
    return _transition(service, actor, report_id, "return", body)


@router.post(
    "/store-admin/reports/{report_id}/return",
    response_model=PeriodicReportResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def return_report_as_store_admin(
    report_id: str, body: ReturnPeriodicReportRequest, actor: _TenantUser, service: _Service
) -> PeriodicReportResponse:
    """担当店舗の店舗管理者が報告を差戻す。"""
    return _transition(service, actor, report_id, "return", body)


@router.post(
    "/inspections",
    response_model=MedicalSafetyInspectionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def record_inspection(
    body: RecordInspectionRequest, actor: _Admin, service: _Service
) -> MedicalSafetyInspectionResponse:
    """法人管理者が医療安全点検結果を記録する。"""
    return to_inspection_response(
        service.record_inspection(
            to_record_inspection_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@router.post(
    "/store-admin/inspections",
    response_model=MedicalSafetyInspectionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def record_inspection_as_store_admin(
    body: RecordInspectionRequest, actor: _TenantUser, service: _Service
) -> MedicalSafetyInspectionResponse:
    """担当店舗の店舗管理者が医療安全点検結果を記録する。"""
    return to_inspection_response(
        service.record_inspection(
            to_record_inspection_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@router.get("/reports", response_model=PeriodicReportListResponse)
def list_reports(
    actor: _TenantUser,
    queries: _Queries,
    store_id: str | None = None,
    kind: str | None = None,
    status: str | None = None,
) -> PeriodicReportListResponse:
    """法人管理者・閲覧者・担当店舗の店舗管理者が定期行政報告の履歴を参照する。"""
    return to_report_list_response(
        queries.list_reports(
            to_report_list_query(store_id, kind, status),
            scope_type="tenant",
            tenant_id=_tenant(actor),
            actor_user_id=actor.user_id,
        )
    )


@router.get("/reports/{report_id}", response_model=PeriodicReportResponse)
def get_report(report_id: str, actor: _TenantUser, queries: _Queries) -> PeriodicReportResponse:
    """法人管理者・閲覧者・担当店舗の店舗管理者が定期行政報告1件の最新改訂を参照する。"""
    return to_report_response(
        queries.get_report(
            report_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
            actor_user_id=actor.user_id,
        )
    )


@router.get("/inspections", response_model=MedicalSafetyInspectionListResponse)
def list_inspections(
    actor: _TenantUser,
    queries: _Queries,
    store_id: str | None = None,
) -> MedicalSafetyInspectionListResponse:
    """法人管理者・閲覧者・担当店舗の店舗管理者が医療安全点検の履歴を参照する。"""
    return to_inspection_list_response(
        queries.list_inspections(
            store_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
            actor_user_id=actor.user_id,
        )
    )


@vendor_router.get("/reports", response_model=PeriodicReportListResponse)
def list_vendor_reports(
    actor: _Vendor,
    queries: _Queries,
    store_id: str | None = None,
    kind: str | None = None,
    status: str | None = None,
) -> PeriodicReportListResponse:
    """ベンダーが定期行政報告の履歴を参照する。"""
    return to_report_list_response(
        queries.list_reports(
            to_report_list_query(store_id, kind, status),
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.get("/reports/{report_id}", response_model=PeriodicReportResponse)
def get_vendor_report(report_id: str, actor: _Vendor, queries: _Queries) -> PeriodicReportResponse:
    """ベンダーが定期行政報告1件の最新改訂を参照する。"""
    return to_report_response(queries.get_report(report_id, scope_type="vendor", tenant_id=None))


@vendor_router.get("/inspections", response_model=MedicalSafetyInspectionListResponse)
def list_vendor_inspections(
    actor: _Vendor,
    queries: _Queries,
    store_id: str | None = None,
) -> MedicalSafetyInspectionListResponse:
    """ベンダーが医療安全点検の履歴を参照する。"""
    return to_inspection_list_response(
        queries.list_inspections(store_id, scope_type="vendor", tenant_id=None)
    )
