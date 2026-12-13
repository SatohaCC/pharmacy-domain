"""法人管理者・店舗管理者・ベンダー向けかかりつけ薬剤師要件評価 API。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field

from app.application.auth.contracts import AuthPrincipal
from app.application.staff.contracts import (
    FamilyPharmacistAssessInput,
    FamilyPharmacistAssessmentView,
    StaffFamilyPharmacistPort,
)
from app.presentation.dependencies import require_tenant_user, verify_csrf_origin
from app.presentation.dto.error import ErrorResponse
from app.presentation.routes.staff import _Admin, _tenant, _Vendor


class FamilyPharmacistAssessRequest(BaseModel):
    """かかりつけ薬剤師要件の評価リクエスト。"""

    model_config = ConfigDict(extra="forbid")
    store_id: str = Field(min_length=1, max_length=100)
    as_of: date


def _service(request: Request) -> StaffFamilyPharmacistPort:
    service: StaffFamilyPharmacistPort = request.app.state.family_pharmacist_service
    return service


_Service = Annotated[StaffFamilyPharmacistPort, Depends(_service)]
_TenantUser = Annotated[AuthPrincipal, Depends(require_tenant_user)]
router = APIRouter(
    prefix="/api/tenant/staff/{staff_id}/family-pharmacist-assessments",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)
vendor_router = APIRouter(
    prefix="/api/vendor/corporations/{corporation_id}/staff/{staff_id}"
    "/family-pharmacist-assessments",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)])
def assess_family_pharmacist(
    staff_id: str,
    actor: _Admin,
    service: _Service,
    body: FamilyPharmacistAssessRequest,
) -> FamilyPharmacistAssessmentView:
    """法人管理者が要件を自動評価し、本人・店舗・未確認根拠を分けて保存する。"""
    return service.assess(
        actor.user_id,
        _tenant(actor),
        staff_id,
        FamilyPharmacistAssessInput(store_id=body.store_id, as_of=body.as_of),
    )


@router.post("/{assessment_id}/finalize", dependencies=[Depends(verify_csrf_origin)])
def finalize_family_pharmacist(
    staff_id: str,
    assessment_id: str,
    actor: _Admin,
    service: _Service,
) -> FamilyPharmacistAssessmentView:
    """法人管理者が不足・未確認根拠のない評価を確定する。"""
    return service.finalize(actor.user_id, _tenant(actor), staff_id, assessment_id)


@router.get("")
def list_family_pharmacist_assessments(
    staff_id: str,
    actor: _TenantUser,
    service: _Service,
) -> tuple[FamilyPharmacistAssessmentView, ...]:
    """法人管理者・一般者・担当店舗の店舗管理者が要件評価を新しい順に参照する。"""
    return service.list_assessments(actor.user_id, _tenant(actor), staff_id)


@router.get("/{assessment_id}")
def get_family_pharmacist_assessment(
    staff_id: str,
    assessment_id: str,
    actor: _TenantUser,
    service: _Service,
) -> FamilyPharmacistAssessmentView:
    """法人管理者・一般者・担当店舗の店舗管理者が要件評価の最新改訂を参照する。"""
    return service.get_assessment(actor.user_id, _tenant(actor), staff_id, assessment_id)


@router.post(
    "/store-admin/assess",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def assess_family_pharmacist_as_store_admin(
    staff_id: str,
    actor: _TenantUser,
    service: _Service,
    body: FamilyPharmacistAssessRequest,
) -> FamilyPharmacistAssessmentView:
    """担当店舗の店舗管理者が要件を自動評価する。"""
    return service.assess(
        actor.user_id,
        _tenant(actor),
        staff_id,
        FamilyPharmacistAssessInput(store_id=body.store_id, as_of=body.as_of),
    )


@router.post("/store-admin/{assessment_id}/finalize", dependencies=[Depends(verify_csrf_origin)])
def finalize_family_pharmacist_as_store_admin(
    staff_id: str,
    assessment_id: str,
    actor: _TenantUser,
    service: _Service,
) -> FamilyPharmacistAssessmentView:
    """担当店舗の店舗管理者が要件評価を確定する。"""
    return service.finalize(actor.user_id, _tenant(actor), staff_id, assessment_id)


@vendor_router.get("")
def list_vendor_family_pharmacist_assessments(
    corporation_id: str,
    staff_id: str,
    actor: _Vendor,
    service: _Service,
) -> tuple[FamilyPharmacistAssessmentView, ...]:
    """ベンダーが対象法人の要件評価を参照する。"""
    return service.list_vendor_assessments(actor.user_id, corporation_id, staff_id)


@vendor_router.get("/{assessment_id}")
def get_vendor_family_pharmacist_assessment(
    corporation_id: str,
    staff_id: str,
    assessment_id: str,
    actor: _Vendor,
    service: _Service,
) -> FamilyPharmacistAssessmentView:
    """ベンダーが対象法人の要件評価を参照する。"""
    return service.get_vendor_assessment(actor.user_id, corporation_id, staff_id, assessment_id)
