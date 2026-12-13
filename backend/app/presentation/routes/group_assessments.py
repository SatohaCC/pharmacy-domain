"""同一グループ判定の確定・履歴・4点セット API。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import AwareDatetime

from app.application.auth.contracts import AuthPrincipal
from app.application.facility_compliance.contracts import (
    GroupAssessmentCommandPort,
    GroupAssessmentQueryPort,
    ListGroupAssessmentsQuery,
)
from app.application.foundation.errors import ApplicationAuthorizationError
from app.presentation.dependencies import (
    get_group_assessment_commands,
    get_group_assessment_queries,
    require_role,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.group_assessments import (
    FourPointSetResponse,
    GroupAssessmentConfirmRequest,
    GroupAssessmentListResponse,
    GroupAssessmentResponse,
)
from app.presentation.mappers.group_assessments import (
    to_confirm_input,
    to_four_point_set_response,
    to_group_assessment_list_response,
    to_group_assessment_response,
)

_Commands = Annotated[GroupAssessmentCommandPort, Depends(get_group_assessment_commands)]
_Queries = Annotated[GroupAssessmentQueryPort, Depends(get_group_assessment_queries)]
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


vendor_router = APIRouter(prefix="/api/vendor/group-assessments", tags=["group-assessments"])


@vendor_router.post(
    "",
    response_model=GroupAssessmentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def confirm_vendor_assessment(
    body: GroupAssessmentConfirmRequest, actor: _VendorAdmin, commands: _Commands
) -> GroupAssessmentResponse:
    """ベンダーが同一グループ判定を確定する。"""
    return to_group_assessment_response(
        commands.confirm_assessment(
            to_confirm_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.get(
    "",
    response_model=GroupAssessmentListResponse,
    responses={422: {"model": ErrorResponse}},
)
def list_vendor_assessments(
    actor: _Vendor,
    queries: _Queries,
    regime_version: str | None = None,
    basis_date: date | None = None,
    corporation_id: str | None = None,
) -> GroupAssessmentListResponse:
    """ベンダーが判定履歴を追記順に取得する。"""
    return to_group_assessment_list_response(
        queries.list_assessments(
            ListGroupAssessmentsQuery(
                regime_version=regime_version,
                basis_date=basis_date,
                corporation_id=corporation_id,
            ),
            scope_type="vendor",
            tenant_id=None,
        )
    )


@vendor_router.get(
    "/{assessment_id}",
    response_model=GroupAssessmentResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def get_vendor_assessment(
    assessment_id: str, actor: _Vendor, queries: _Queries
) -> GroupAssessmentResponse:
    """ベンダーが判定1件を取得する。"""
    return to_group_assessment_response(
        queries.get_assessment(assessment_id, scope_type="vendor", tenant_id=None)
    )


tenant_router = APIRouter(prefix="/api/tenant/group-assessments", tags=["group-assessments"])


@tenant_router.post(
    "",
    response_model=GroupAssessmentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def confirm_tenant_assessment(
    body: GroupAssessmentConfirmRequest, actor: _TenantAdmin, commands: _Commands
) -> GroupAssessmentResponse:
    """法人管理者が自法人を含む同一グループ判定を確定する。"""
    return to_group_assessment_response(
        commands.confirm_assessment(
            to_confirm_input(body, recorded_by=actor.user_id),
            actor_user_id=actor.user_id,
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@tenant_router.get(
    "",
    response_model=GroupAssessmentListResponse,
    responses={422: {"model": ErrorResponse}},
)
def list_tenant_assessments(
    actor: _TenantReader,
    queries: _Queries,
    regime_version: str | None = None,
    basis_date: date | None = None,
) -> GroupAssessmentListResponse:
    """法人管理者が自法人の判定履歴を取得する。"""
    return to_group_assessment_list_response(
        queries.list_assessments(
            ListGroupAssessmentsQuery(
                regime_version=regime_version,
                basis_date=basis_date,
                corporation_id=None,
            ),
            scope_type="tenant",
            tenant_id=_tenant(actor),
        )
    )


@tenant_router.get(
    "/{assessment_id}",
    response_model=GroupAssessmentResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def get_tenant_assessment(
    assessment_id: str, actor: _TenantReader, queries: _Queries
) -> GroupAssessmentResponse:
    """法人管理者が自法人の判定1件を取得する。"""
    return to_group_assessment_response(
        queries.get_assessment(assessment_id, scope_type="tenant", tenant_id=_tenant(actor))
    )


four_point_vendor_router = APIRouter(prefix="/api/vendor/stores", tags=["group-assessments"])


@four_point_vendor_router.get(
    "/{store_id}/dispensing-point",
    response_model=FourPointSetResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def get_vendor_four_point_set(
    store_id: str,
    as_of: date,
    actor: _Vendor,
    queries: _Queries,
    recorded_as_of: AwareDatetime | None = None,
) -> FourPointSetResponse:
    """ベンダーが調剤実施日時点の4点セットを取得する。"""
    return to_four_point_set_response(
        queries.get_four_point_set(
            store_id,
            as_of=as_of,
            recorded_as_of=recorded_as_of,
            scope_type="vendor",
            tenant_id=None,
            actor_user_id=actor.user_id,
        )
    )


four_point_tenant_router = APIRouter(prefix="/api/tenant/stores", tags=["group-assessments"])


@four_point_tenant_router.get(
    "/{store_id}/dispensing-point",
    response_model=FourPointSetResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def get_tenant_four_point_set(
    store_id: str,
    as_of: date,
    actor: _TenantReader,
    queries: _Queries,
    recorded_as_of: AwareDatetime | None = None,
) -> FourPointSetResponse:
    """法人管理者が自店舗の調剤実施日時点の4点セットを取得する。"""
    return to_four_point_set_response(
        queries.get_four_point_set(
            store_id,
            as_of=as_of,
            recorded_as_of=recorded_as_of,
            scope_type="tenant",
            tenant_id=_tenant(actor),
            actor_user_id=actor.user_id,
        )
    )
