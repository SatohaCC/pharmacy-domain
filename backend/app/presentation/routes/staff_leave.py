"""法人管理者・ベンダー向けスタッフ休業・復職 API。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.application.staff.contracts import (
    LeaveCategoryLiteral,
    RecordStaffReturnInput,
    StaffLeaveInput,
    StaffLeavePort,
    StaffLeaveView,
    TenureBasisView,
)
from app.presentation.dependencies import verify_csrf_origin
from app.presentation.dto.error import ErrorResponse
from app.presentation.routes.staff import _Admin, _tenant, _Vendor


class StaffLeaveRequest(BaseModel):
    """休業登録リクエスト。"""

    model_config = ConfigDict(extra="forbid")
    category: LeaveCategoryLiteral
    store_id: str = Field(min_length=1, max_length=100)
    start_date: date
    end_date: date | None = None

    def to_input(self) -> StaffLeaveInput:
        """アプリケーション入力へ変換する。"""
        return StaffLeaveInput(
            category=self.category,
            store_id=self.store_id,
            start_date=self.start_date,
            end_date=self.end_date,
        )


class RecordStaffReturnRequest(BaseModel):
    """復職登録リクエスト。"""

    model_config = ConfigDict(extra="forbid")
    return_date: date
    return_store_id: str = Field(min_length=1, max_length=100)

    def to_input(self) -> RecordStaffReturnInput:
        """アプリケーション入力へ変換する。"""
        return RecordStaffReturnInput(
            return_date=self.return_date,
            return_store_id=self.return_store_id,
        )


def _service(request: Request) -> StaffLeavePort:
    service: StaffLeavePort = request.app.state.staff_leave_service
    return service


_Service = Annotated[StaffLeavePort, Depends(_service)]
router = APIRouter(
    prefix="/api/tenant/staff/{staff_id}/leave",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)
vendor_router = APIRouter(
    prefix="/api/vendor/corporations/{corporation_id}/staff/{staff_id}/leave",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@router.get("")
def list_staff_leave(
    staff_id: str,
    actor: _Admin,
    service: _Service,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[StaffLeaveView, ...]:
    """法人管理者が自法人の休業・復職記録を照会する。"""
    return service.list_records(
        actor.user_id, _tenant(actor), staff_id, recorded_as_of=recorded_as_of
    )


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)])
def register_staff_leave(
    staff_id: str,
    actor: _Admin,
    service: _Service,
    body: StaffLeaveRequest,
) -> StaffLeaveView:
    """法人管理者が自法人の休業を登録する。権限・セッションは変更しない。"""
    return service.register_leave(actor.user_id, _tenant(actor), staff_id, body.to_input())


@router.post("/{record_id}/return", dependencies=[Depends(verify_csrf_origin)])
def record_staff_return(
    staff_id: str,
    record_id: str,
    actor: _Admin,
    service: _Service,
    body: RecordStaffReturnRequest,
) -> StaffLeaveView:
    """法人管理者が自法人の復職を記録する。権限・セッションは復活させない。"""
    return service.record_return(
        actor.user_id, _tenant(actor), staff_id, record_id, body.to_input()
    )


@router.get("/tenure-basis")
def get_staff_tenure_basis(
    staff_id: str,
    actor: _Admin,
    service: _Service,
    store_id: str,
    as_of: date | None = None,
) -> TenureBasisView:
    """法人管理者が店舗別の合算在籍期間と算定根拠を参照する。"""
    return service.get_tenure_basis(actor.user_id, _tenant(actor), staff_id, store_id, as_of)


@vendor_router.get("")
def list_vendor_staff_leave(
    corporation_id: str,
    staff_id: str,
    actor: _Vendor,
    service: _Service,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[StaffLeaveView, ...]:
    """ベンダーが対象法人の休業・復職記録を照会する。"""
    return service.list_vendor_records(
        actor.user_id, corporation_id, staff_id, recorded_as_of=recorded_as_of
    )


@vendor_router.post(
    "", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)]
)
def register_vendor_staff_leave(
    corporation_id: str,
    staff_id: str,
    actor: _Vendor,
    service: _Service,
    body: StaffLeaveRequest,
) -> StaffLeaveView:
    """ベンダーが対象法人の休業を登録する。"""
    return service.register_vendor_leave(actor.user_id, corporation_id, staff_id, body.to_input())


@vendor_router.post("/{record_id}/return", dependencies=[Depends(verify_csrf_origin)])
def record_vendor_staff_return(
    corporation_id: str,
    staff_id: str,
    record_id: str,
    actor: _Vendor,
    service: _Service,
    body: RecordStaffReturnRequest,
) -> StaffLeaveView:
    """ベンダーが対象法人の復職を記録する。"""
    return service.record_vendor_return(
        actor.user_id, corporation_id, staff_id, record_id, body.to_input()
    )


@vendor_router.get("/tenure-basis")
def get_vendor_staff_tenure_basis(
    corporation_id: str,
    staff_id: str,
    actor: _Vendor,
    service: _Service,
    store_id: str,
    as_of: date | None = None,
) -> TenureBasisView:
    """ベンダーが対象法人の店舗別合算在籍期間と算定根拠を参照する。"""
    return service.get_vendor_tenure_basis(actor.user_id, corporation_id, staff_id, store_id, as_of)
