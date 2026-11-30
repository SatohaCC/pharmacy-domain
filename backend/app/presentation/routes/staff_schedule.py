"""スタッフ向け営業時間 API。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from app.application.auth.contracts import AuthPrincipal
from app.application.staff.contracts import StaffSchedulePort
from app.application.store.contracts import StoreScheduleData
from app.presentation.dependencies import require_any_role, verify_csrf_origin
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.store_operations import (
    StoreOperationRequest,
    StoreOperationRevisionResponse,
    StoreScheduleRequestData,
)
from app.presentation.routes.staff import _Admin, _tenant


def _service(request: Request) -> StaffSchedulePort:
    service: StaffSchedulePort = request.app.state.staff_schedule_service
    return service


_Service = Annotated[StaffSchedulePort, Depends(_service)]
_Staff = Annotated[
    AuthPrincipal,
    Depends(require_any_role("tenant_admin", "pharmacist", "clerk", scope_type="tenant")),
]
router = APIRouter(
    prefix="/api/tenant",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@router.put(
    "/staff/{staff_id}/store-schedule-access/{store_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_csrf_origin)],
)
def grant_access(staff_id: str, store_id: str, actor: _Admin, service: _Service) -> None:
    """法人管理者が営業時間更新権限を付与する。"""
    service.set_access(actor.user_id, _tenant(actor), staff_id, store_id, enabled=True)


@router.delete(
    "/staff/{staff_id}/store-schedule-access/{store_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_csrf_origin)],
)
def revoke_access(staff_id: str, store_id: str, actor: _Admin, service: _Service) -> None:
    """法人管理者が営業時間更新権限を取り消す。"""
    service.set_access(actor.user_id, _tenant(actor), staff_id, store_id, enabled=False)


@router.get("/stores/{store_id}/schedule")
def get_schedule(
    store_id: str, actor: _Staff, service: _Service, as_of: date | None = None
) -> StoreScheduleData | None:
    """権限を持つスタッフが営業時間を取得する。"""
    return service.get(actor.user_id, _tenant(actor), store_id, as_of)


@router.post(
    "/stores/{store_id}/schedule",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_csrf_origin)],
)
def save_schedule(
    store_id: str,
    actor: _Staff,
    service: _Service,
    body: StoreOperationRequest[StoreScheduleRequestData],
) -> StoreOperationRevisionResponse:
    """権限を持つスタッフが営業時間を改訂する。"""
    result = service.save(
        actor.user_id,
        _tenant(actor),
        store_id,
        body.valid_from,
        body.evidence,
        body.data.to_input(),
    )
    return StoreOperationRevisionResponse.model_validate(result)
