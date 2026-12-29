"""法人内の管理薬剤師就任 API。"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.application.auth.contracts import AuthPrincipal
from app.application.staff.contracts import (
    FacilityNotificationStatus,
    ManagingPharmacistAssessment,
    StaffAppointmentHistoryView,
    StaffAppointmentInput,
    StaffAppointmentsPort,
    StaffAppointmentView,
    StoreManagingPharmacistHistoryView,
    StoreManagingPharmacistView,
)
from app.presentation.dependencies import require_tenant_user, verify_csrf_origin
from app.presentation.dto.error import ErrorResponse
from app.presentation.routes.staff import _Admin, _AdminOrViewer, _tenant, _Vendor


class StaffAppointmentRequest(BaseModel):
    """就任時の勤務条件と申告・確認の状態を受け取る。"""

    model_config = ConfigDict(extra="forbid")
    store_id: str = Field(min_length=1)
    valid_from: date
    valid_to: date | None = None
    tenure_from: date
    tenure_to: date | None = None
    weekly_hours: Decimal = Field(ge=0, le=168)
    declaration: Literal["unreported", "declared", "confirmed"] | None = None
    grant_store_admin: bool = False

    def to_input(self) -> StaffAppointmentInput:
        """アプリケーション入力へ変換する。"""
        return StaffAppointmentInput(
            self.store_id,
            self.valid_from,
            self.valid_to,
            self.tenure_from,
            self.tenure_to,
            self.weekly_hours,
            self.declaration,
            grant_store_admin=self.grant_store_admin,
        )


def _service(request: Request) -> StaffAppointmentsPort:
    service: StaffAppointmentsPort = request.app.state.staff_appointments_service
    return service


_Service = Annotated[StaffAppointmentsPort, Depends(_service)]
router = APIRouter(
    prefix="/api/tenant/staff/{staff_id}/appointments",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@router.get("/history")
def list_appointment_history(
    staff_id: str, actor: _AdminOrViewer, service: _Service
) -> tuple[StaffAppointmentHistoryView, ...]:
    """過去・現在・予定の就任を店舗名と就任期間で取得する。"""
    return service.list_appointment_history(actor.user_id, _tenant(actor), staff_id)


vendor_router = APIRouter(
    prefix="/api/vendor/corporations/{corporation_id}/staff/{staff_id}/appointments",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@vendor_router.get("/history")
def list_vendor_appointment_history(
    corporation_id: str, staff_id: str, actor: _Vendor, service: _Service
) -> tuple[StaffAppointmentHistoryView, ...]:
    """ベンダーが選択した法人の就任歴を店舗名と就任期間で読み取り専用で取得する。"""
    return service.list_vendor_appointment_history(actor.user_id, corporation_id, staff_id)


@router.get("")
def list_appointments(
    staff_id: str,
    actor: _AdminOrViewer,
    service: _Service,
    as_of: date,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[StaffAppointmentView, ...]:
    """指定時点における就任を取得する。"""
    return service.list_appointments(actor.user_id, _tenant(actor), staff_id, as_of, recorded_as_of)


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)])
def register_appointment(
    staff_id: str,
    actor: _Admin,
    service: _Service,
    body: StaffAppointmentRequest,
) -> StaffAppointmentView:
    """管理薬剤師の就任を登録する。"""
    return service.save(actor.user_id, _tenant(actor), staff_id, None, body.to_input())


@router.put("/{appointment_id}", dependencies=[Depends(verify_csrf_origin)])
def correct_appointment(
    staff_id: str,
    appointment_id: str,
    actor: _Admin,
    service: _Service,
    body: StaffAppointmentRequest,
) -> StaffAppointmentView:
    """就任の訂正、兼務申告または確認を追記する。"""
    return service.save(actor.user_id, _tenant(actor), staff_id, appointment_id, body.to_input())


@router.get("/assessment")
def assess_appointment(
    staff_id: str,
    store_id: str,
    as_of: date,
    notification_status: FacilityNotificationStatus,
    actor: _AdminOrViewer,
    service: _Service,
    recorded_as_of: AwareDatetime | None = None,
) -> ManagingPharmacistAssessment:
    """施設基準側の届出状態と指定時点の就任・資格から要件を判定する。"""
    return service.assess_requirements(
        actor.user_id,
        _tenant(actor),
        staff_id,
        store_id,
        as_of,
        notification_status,
        recorded_as_of,
    )


class StoreManagingPharmacistRequest(BaseModel):
    """店舗設定画面からの任命要求。就任日必須・退任日任意。"""

    model_config = ConfigDict(extra="forbid")
    staff_id: str = Field(min_length=1, max_length=128)
    valid_from: date
    valid_to: date | None = None
    tenure_from: date
    weekly_hours: Decimal = Field(ge=0, le=168)


_TenantUser = Annotated[AuthPrincipal, Depends(require_tenant_user)]
store_router = APIRouter(
    prefix="/api/tenant/stores/{store_id}/managing-pharmacist",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@store_router.get("")
def get_store_managing_pharmacist(
    store_id: str, actor: _TenantUser, service: _Service
) -> StoreManagingPharmacistView:
    """店舗所属薬剤師の候補と任命履歴（店舗管理者＋設定変更権限のみ）。"""
    return service.get_store_managing_pharmacist(actor.user_id, _tenant(actor), store_id)


@store_router.post(
    "", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)]
)
def appoint_store_managing_pharmacist(
    store_id: str,
    body: StoreManagingPharmacistRequest,
    actor: _TenantUser,
    service: _Service,
) -> StoreManagingPharmacistHistoryView:
    """店舗所属薬剤師を管理薬剤師へ任命する。"""
    return service.appoint_store_managing_pharmacist(
        actor.user_id,
        _tenant(actor),
        store_id,
        body.staff_id,
        body.valid_from,
        body.valid_to,
        body.tenure_from,
        body.weekly_hours,
    )
