"""法人管理者・店舗管理者・ベンダー向け施設基準の適合性評価・届出 API。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from app.application.auth.contracts import AuthPrincipal
from app.application.facility_compliance.contracts import (
    FacilityStandardCommandPort,
    FacilityStandardQueryPort,
)
from app.presentation.dependencies import (
    get_facility_standard_commands,
    get_facility_standard_queries,
    require_role,
    require_tenant_user,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.facility_standards import (
    AssessComplianceRequest,
    ComplianceAssessmentListResponse,
    ComplianceAssessmentResponse,
    DraftNotificationRequest,
    ExternalSummaryResponse,
    NotificationListResponse,
    NotificationResponse,
    RegisterExternalSummaryRequest,
    SubmitNotificationRequest,
)
from app.presentation.mappers.facility_standards import (
    to_assess_input,
    to_assessment_list_response,
    to_assessment_response,
    to_draft_input,
    to_list_query,
    to_notification_list_response,
    to_notification_response,
    to_register_summary_input,
    to_submit_input,
    to_summary_response,
)


def _service(request: Request) -> FacilityStandardCommandPort:
    return get_facility_standard_commands(request)


def _queries(request: Request) -> FacilityStandardQueryPort:
    return get_facility_standard_queries(request)


def _tenant(principal: AuthPrincipal) -> str:
    if principal.tenant_id is None:
        from app.application.foundation.errors import ApplicationAuthorizationError

        raise ApplicationAuthorizationError("所属法人が必要です。")
    return principal.tenant_id


_Service = Annotated[FacilityStandardCommandPort, Depends(_service)]
_Queries = Annotated[FacilityStandardQueryPort, Depends(_queries)]
_Admin = Annotated[AuthPrincipal, Depends(require_role("tenant_admin", scope_type="tenant"))]
_TenantUser = Annotated[AuthPrincipal, Depends(require_tenant_user)]
_Vendor = Annotated[AuthPrincipal, Depends(require_vendor_user)]

router = APIRouter(
    prefix="/api/tenant/facility-standards",
    tags=["facility-standards"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)
vendor_router = APIRouter(
    prefix="/api/vendor/facility-standards",
    tags=["facility-standards"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 422)},
)


@router.post(
    "/external-summaries",
    response_model=ExternalSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def register_external_summary(
    body: RegisterExternalSummaryRequest, actor: _Admin, service: _Service
) -> ExternalSummaryResponse:
    """法人管理者が外部実績サマリーを登録する。"""
    return to_summary_response(
        service.register_external_summary(
            to_register_summary_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@router.post(
    "/store-admin/external-summaries",
    response_model=ExternalSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def register_external_summary_as_store_admin(
    body: RegisterExternalSummaryRequest, actor: _TenantUser, service: _Service
) -> ExternalSummaryResponse:
    """担当店舗の店舗管理者が外部実績サマリーを登録する。"""
    return to_summary_response(
        service.register_external_summary(
            to_register_summary_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@router.post(
    "/assessments",
    response_model=ComplianceAssessmentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def assess_compliance(
    body: AssessComplianceRequest, actor: _Admin, service: _Service
) -> ComplianceAssessmentResponse:
    """法人管理者が適合性評価を実行する。根拠不足時は判定不能を明示する。"""
    return to_assessment_response(
        service.assess_compliance(
            to_assess_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@router.post(
    "/store-admin/assessments",
    response_model=ComplianceAssessmentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def assess_compliance_as_store_admin(
    body: AssessComplianceRequest, actor: _TenantUser, service: _Service
) -> ComplianceAssessmentResponse:
    """担当店舗の店舗管理者が適合性評価を実行する。"""
    return to_assessment_response(
        service.assess_compliance(
            to_assess_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@router.post(
    "/notifications/drafts",
    response_model=NotificationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def draft_notification(
    body: DraftNotificationRequest, actor: _Admin, service: _Service
) -> NotificationResponse:
    """法人管理者が行政届出の下書きを作成する。"""
    return to_notification_response(
        service.draft_notification(
            to_draft_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@router.post(
    "/store-admin/notifications/drafts",
    response_model=NotificationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def draft_notification_as_store_admin(
    body: DraftNotificationRequest, actor: _TenantUser, service: _Service
) -> NotificationResponse:
    """担当店舗の店舗管理者が行政届出の下書きを作成する。"""
    return to_notification_response(
        service.draft_notification(
            to_draft_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


def _transition(
    service: _Service,
    actor: AuthPrincipal,
    notification_id: str,
    action: str,
    body: SubmitNotificationRequest | None,
) -> NotificationResponse:
    """届出の状態遷移を実行する。"""
    tenant_id = _tenant(actor)
    if action == "submit":
        assert body is not None  # 提出時のみ参照する
        item = service.submit_notification(
            notification_id,
            to_submit_input(body),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=tenant_id,
        )
    elif action == "confirm":
        item = service.confirm_notification(
            notification_id,
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=tenant_id,
        )
    elif action == "correct":
        item = service.begin_correction(
            notification_id,
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=tenant_id,
        )
    else:
        item = service.withdraw_notification(
            notification_id,
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=tenant_id,
        )
    return to_notification_response(item)


@router.post(
    "/notifications/{notification_id}/submit",
    response_model=NotificationResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def submit_notification(
    notification_id: str, body: SubmitNotificationRequest, actor: _Admin, service: _Service
) -> NotificationResponse:
    """法人管理者が届出を提出し、提出時点の根拠を固定する。"""
    return _transition(service, actor, notification_id, "submit", body)


@router.post(
    "/store-admin/notifications/{notification_id}/submit",
    response_model=NotificationResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def submit_notification_as_store_admin(
    notification_id: str, body: SubmitNotificationRequest, actor: _TenantUser, service: _Service
) -> NotificationResponse:
    """担当店舗の店舗管理者が届出を提出する。"""
    return _transition(service, actor, notification_id, "submit", body)


@router.post(
    "/notifications/{notification_id}/confirm",
    response_model=NotificationResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def confirm_notification(
    notification_id: str, actor: _Admin, service: _Service
) -> NotificationResponse:
    """法人管理者が提出済みの届出を確認済みとして確定する。"""
    return _transition(service, actor, notification_id, "confirm", None)


@router.post(
    "/store-admin/notifications/{notification_id}/confirm",
    response_model=NotificationResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def confirm_notification_as_store_admin(
    notification_id: str, actor: _TenantUser, service: _Service
) -> NotificationResponse:
    """担当店舗の店舗管理者が届出を確認済みとして確定する。"""
    return _transition(service, actor, notification_id, "confirm", None)


@router.post(
    "/notifications/{notification_id}/correct",
    response_model=NotificationResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def begin_correction(
    notification_id: str, actor: _Admin, service: _Service
) -> NotificationResponse:
    """法人管理者が提出済みの届出を補正中へ移す。"""
    return _transition(service, actor, notification_id, "correct", None)


@router.post(
    "/store-admin/notifications/{notification_id}/correct",
    response_model=NotificationResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def begin_correction_as_store_admin(
    notification_id: str, actor: _TenantUser, service: _Service
) -> NotificationResponse:
    """担当店舗の店舗管理者が届出を補正中へ移す。"""
    return _transition(service, actor, notification_id, "correct", None)


@router.post(
    "/notifications/{notification_id}/withdraw",
    response_model=NotificationResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def withdraw_notification(
    notification_id: str, actor: _Admin, service: _Service
) -> NotificationResponse:
    """法人管理者が届出を取り下げる。"""
    return _transition(service, actor, notification_id, "withdraw", None)


@router.post(
    "/store-admin/notifications/{notification_id}/withdraw",
    response_model=NotificationResponse,
    dependencies=[Depends(verify_csrf_origin)],
)
def withdraw_notification_as_store_admin(
    notification_id: str, actor: _TenantUser, service: _Service
) -> NotificationResponse:
    """担当店舗の店舗管理者が届出を取り下げる。"""
    return _transition(service, actor, notification_id, "withdraw", None)


@router.get("/external-summaries", response_model=list[ExternalSummaryResponse])
def list_external_summaries(
    store_id: str, actor: _TenantUser, queries: _Queries
) -> list[ExternalSummaryResponse]:
    """法人管理者・店舗管理者・閲覧者が対象店舗の外部実績サマリーを参照する。"""
    return [
        to_summary_response(item)
        for item in queries.list_external_summaries(
            store_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
            actor_user_id=actor.user_id,
        )
    ]


@router.get("/assessments", response_model=ComplianceAssessmentListResponse)
def list_assessments(
    actor: _TenantUser,
    queries: _Queries,
    store_id: str | None = None,
    requirement_version_id: str | None = None,
) -> ComplianceAssessmentListResponse:
    """法人管理者・店舗管理者・閲覧者が適合性評価の履歴を参照する。"""
    return to_assessment_list_response(
        queries.list_assessments(
            to_list_query(store_id, requirement_version_id),
            scope_type="tenant",
            tenant_id=_tenant(actor),
            actor_user_id=actor.user_id,
        )
    )


@router.get("/notifications", response_model=NotificationListResponse)
def list_notifications(
    actor: _TenantUser,
    queries: _Queries,
    store_id: str | None = None,
    requirement_version_id: str | None = None,
) -> NotificationListResponse:
    """法人管理者・店舗管理者・閲覧者が行政届出の履歴を参照する。"""
    return to_notification_list_response(
        queries.list_notifications(
            to_list_query(store_id, requirement_version_id),
            scope_type="tenant",
            tenant_id=_tenant(actor),
            actor_user_id=actor.user_id,
        )
    )


@router.get("/notifications/{notification_id}", response_model=NotificationResponse)
def get_notification(
    notification_id: str, actor: _TenantUser, queries: _Queries
) -> NotificationResponse:
    """法人管理者・店舗管理者・閲覧者が行政届出1件の最新改訂を参照する。"""
    return to_notification_response(
        queries.get_notification(
            notification_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
            actor_user_id=actor.user_id,
        )
    )


@vendor_router.get("/assessments", response_model=ComplianceAssessmentListResponse)
def list_vendor_assessments(
    actor: _Vendor,
    queries: _Queries,
    store_id: str | None = None,
    requirement_version_id: str | None = None,
) -> ComplianceAssessmentListResponse:
    """ベンダーが適合性評価の履歴を参照する。"""
    return to_assessment_list_response(
        queries.list_assessments(
            to_list_query(store_id, requirement_version_id),
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.get("/notifications", response_model=NotificationListResponse)
def list_vendor_notifications(
    actor: _Vendor,
    queries: _Queries,
    store_id: str | None = None,
    requirement_version_id: str | None = None,
) -> NotificationListResponse:
    """ベンダーが行政届出の履歴を参照する。"""
    return to_notification_list_response(
        queries.list_notifications(
            to_list_query(store_id, requirement_version_id),
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.get("/notifications/{notification_id}", response_model=NotificationResponse)
def get_vendor_notification(
    notification_id: str, actor: _Vendor, queries: _Queries
) -> NotificationResponse:
    """ベンダーが行政届出1件の最新改訂を参照する。"""
    return to_notification_response(
        queries.get_notification(notification_id, scope_type="vendor", tenant_id=None)
    )
