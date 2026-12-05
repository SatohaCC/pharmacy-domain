"""法人管理者向けスタッフ資格 API。"""

from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.application.staff.contracts import (
    QualificationInput,
    QualificationView,
    StaffQualificationsPort,
)
from app.presentation.dependencies import verify_csrf_origin
from app.presentation.dto.error import ErrorResponse
from app.presentation.routes.staff import _Admin, _AdminOrViewer, _tenant, _Vendor


class QualificationRequest(BaseModel):
    """資格の四項目を登録する。"""

    model_config = ConfigDict(extra="forbid")
    kind: str = Field(min_length=1, max_length=100)
    identifier: str = Field(min_length=1, max_length=100, repr=False)
    experience_years: Decimal = Field(ge=0)
    valid_from: date
    valid_to: date | None = None

    def to_input(self) -> QualificationInput:
        """アプリケーション入力へ変換する。"""
        return QualificationInput(
            self.kind, self.identifier, self.experience_years, self.valid_from, self.valid_to
        )


def _service(request: Request) -> StaffQualificationsPort:
    service: StaffQualificationsPort = request.app.state.staff_qualifications_service
    return service


_Service = Annotated[StaffQualificationsPort, Depends(_service)]
router = APIRouter(
    prefix="/api/tenant/staff/{staff_id}/qualifications",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)
vendor_router = APIRouter(
    prefix="/api/vendor/corporations/{corporation_id}/staff/{staff_id}/qualifications",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@vendor_router.get("")
def list_vendor_qualifications(
    corporation_id: str,
    staff_id: str,
    actor: _Vendor,
    service: _Service,
    as_of: date,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[QualificationView, ...]:
    """ベンダーが対象法人のスタッフ資格を有効日・記録日時で照会する。"""
    return service.list_vendor_qualifications(
        actor.user_id, corporation_id, staff_id, as_of, recorded_as_of
    )


@vendor_router.post(
    "", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)]
)
def register_vendor_qualification(
    corporation_id: str,
    staff_id: str,
    actor: _Vendor,
    service: _Service,
    body: QualificationRequest,
) -> QualificationView:
    """ベンダーが対象法人のスタッフに資格を登録する。"""
    return service.save_vendor_qualification(
        actor.user_id, corporation_id, staff_id, None, body.to_input()
    )


@vendor_router.put("/{qualification_id}", dependencies=[Depends(verify_csrf_origin)])
def correct_vendor_qualification(
    corporation_id: str,
    staff_id: str,
    qualification_id: str,
    actor: _Vendor,
    service: _Service,
    body: QualificationRequest,
) -> QualificationView:
    """ベンダーが対象法人のスタッフ資格情報の訂正を追記する。"""
    return service.save_vendor_qualification(
        actor.user_id, corporation_id, staff_id, qualification_id, body.to_input()
    )


@router.get("")
def list_qualifications(
    staff_id: str,
    actor: _AdminOrViewer,
    service: _Service,
    as_of: date,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[QualificationView, ...]:
    """有効日と記録日時を指定して資格を取得する。"""
    return service.list_qualifications(
        actor.user_id, _tenant(actor), staff_id, as_of, recorded_as_of
    )


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)])
def register_qualification(
    staff_id: str, actor: _Admin, service: _Service, body: QualificationRequest
) -> QualificationView:
    """スタッフに資格を登録する。"""
    return service.save(actor.user_id, _tenant(actor), staff_id, None, body.to_input())


@router.put("/{qualification_id}", dependencies=[Depends(verify_csrf_origin)])
def correct_qualification(
    staff_id: str,
    qualification_id: str,
    actor: _Admin,
    service: _Service,
    body: QualificationRequest,
) -> QualificationView:
    """資格情報の訂正を追記する。"""
    return service.save(actor.user_id, _tenant(actor), staff_id, qualification_id, body.to_input())
