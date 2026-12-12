"""法人管理者向けの所属契約・店舗配属 API。"""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.application.staff.contracts import (
    StaffRelationHistoryView,
    StaffRelationInput,
    StaffRelationsPort,
    StaffRelationView,
)
from app.presentation.dependencies import verify_csrf_origin
from app.presentation.dto.error import ErrorResponse
from app.presentation.routes.staff import _Admin, _AdminOrViewer, _tenant, _Vendor


class _PeriodRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valid_from: date
    valid_to: date | None = None


class StaffContractRequest(_PeriodRequest):
    """雇用・派遣・業務委託等の所属契約。"""

    kind: Literal["contract"]
    category: str = Field(min_length=1, max_length=100)


class StaffAssignmentRequest(_PeriodRequest):
    """主・副の指定を持たない店舗配属。"""

    kind: Literal["assignment"]
    category: Literal["regular", "support", "intern", "other"]
    store_id: str = Field(min_length=1)


class StaffRelationEndRequest(BaseModel):
    """所属または配属の終了日。"""

    model_config = ConfigDict(extra="forbid")
    end_date: date


_Body = Annotated[StaffContractRequest | StaffAssignmentRequest, Field(discriminator="kind")]


def _input(body: _Body) -> StaffRelationInput:
    return StaffRelationInput(
        body.category,
        body.valid_from,
        body.valid_to,
        body.store_id if isinstance(body, StaffAssignmentRequest) else None,
    )


def _service(request: Request) -> StaffRelationsPort:
    service: StaffRelationsPort = request.app.state.staff_relations_service
    return service


_Service = Annotated[StaffRelationsPort, Depends(_service)]
router = APIRouter(
    prefix="/api/tenant/staff/{staff_id}/relations",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)
_write = [Depends(verify_csrf_origin)]
vendor_router = APIRouter(
    prefix="/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@vendor_router.get("")
def list_vendor_assignments(
    corporation_id: str, staff_id: str, actor: _Vendor, service: _Service, as_of: date
) -> tuple[StaffRelationView, ...]:
    """ベンダーが選択したスタッフの店舗配属を基準日で照会する。"""
    return service.list_vendor_assignments(actor.user_id, corporation_id, staff_id, as_of)


@vendor_router.post("", status_code=status.HTTP_201_CREATED, dependencies=_write)
def create_vendor_assignment(
    corporation_id: str,
    staff_id: str,
    body: StaffAssignmentRequest,
    actor: _Vendor,
    service: _Service,
) -> StaffRelationView:
    """ベンダーが選択したスタッフを店舗に配属する。"""
    return service.add_vendor_assignment(actor.user_id, corporation_id, staff_id, _input(body))


@vendor_router.get("/history")
def list_vendor_assignment_history(
    corporation_id: str,
    staff_id: str,
    actor: _Vendor,
    service: _Service,
    kind: Literal["assignment", "contract"] | None = None,
    include_cancelled: bool = False,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[StaffRelationHistoryView, ...]:
    """ベンダーが選択した法人の店舗配属を全期間・店舗名・取消状態付きで取得する。"""
    return service.list_vendor_assignment_history(
        actor.user_id, corporation_id, staff_id, kind, include_cancelled, recorded_as_of
    )


@vendor_router.get("/{relation_id}/revisions")
def list_vendor_assignment_revisions(
    corporation_id: str, staff_id: str, relation_id: str, actor: _Vendor, service: _Service
) -> tuple[StaffRelationView, ...]:
    """ベンダーが選択した法人の店舗配属の各改訂を記録日時・記録者とともに取得する。"""
    return service.list_vendor_assignment_revisions(
        actor.user_id, corporation_id, staff_id, relation_id
    )


@vendor_router.put("/{relation_id}", dependencies=_write)
def correct_vendor_assignment(
    corporation_id: str,
    staff_id: str,
    relation_id: str,
    body: StaffAssignmentRequest,
    actor: _Vendor,
    service: _Service,
) -> StaffRelationView:
    """ベンダーが選択した法人の店舗配属の記載を訂正する。"""
    return service.correct_vendor_assignment(
        actor.user_id, corporation_id, staff_id, relation_id, _input(body)
    )


@vendor_router.post("/{relation_id}/end", dependencies=_write)
def end_vendor_assignment(
    corporation_id: str,
    staff_id: str,
    relation_id: str,
    body: StaffRelationEndRequest,
    actor: _Vendor,
    service: _Service,
) -> StaffRelationView:
    """ベンダーが選択した法人の店舗配属を終了する。"""
    return service.end_vendor_assignment(
        actor.user_id, corporation_id, staff_id, relation_id, body.end_date
    )


@vendor_router.post(
    "/{relation_id}/change", status_code=status.HTTP_201_CREATED, dependencies=_write
)
def change_vendor_assignment(
    corporation_id: str,
    staff_id: str,
    relation_id: str,
    body: StaffAssignmentRequest,
    actor: _Vendor,
    service: _Service,
) -> StaffRelationView:
    """ベンダーが選択した法人の店舗配属を異動として切り替える。"""
    return service.change_vendor_assignment(
        actor.user_id, corporation_id, staff_id, relation_id, _input(body)
    )


@vendor_router.post("/{relation_id}/cancel", dependencies=_write)
def cancel_vendor_assignment(
    corporation_id: str, staff_id: str, relation_id: str, actor: _Vendor, service: _Service
) -> StaffRelationView:
    """ベンダーが選択した法人の店舗配属だけを取り消す改訂を追記する。"""
    return service.cancel_vendor_assignment(actor.user_id, corporation_id, staff_id, relation_id)


@router.get("/history")
def list_relation_history(
    staff_id: str,
    actor: _AdminOrViewer,
    service: _Service,
    kind: Literal["assignment", "contract"] | None = None,
    include_cancelled: bool = False,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[StaffRelationHistoryView, ...]:
    """全期間の所属・配属を、店舗名・取消状態・改訂数付きで取得する。"""
    return service.list_relation_history(
        actor.user_id, _tenant(actor), staff_id, kind, include_cancelled, recorded_as_of
    )


@router.get("/{relation_id}/revisions")
def list_relation_revisions(
    staff_id: str, relation_id: str, actor: _AdminOrViewer, service: _Service
) -> tuple[StaffRelationView, ...]:
    """対象の各改訂を記録日時・記録者とともに取得する。"""
    return service.list_relation_revisions(actor.user_id, _tenant(actor), staff_id, relation_id)


@router.post("/{relation_id}/cancel", dependencies=_write)
def cancel_relation(
    staff_id: str, relation_id: str, actor: _Admin, service: _Service
) -> StaffRelationView:
    """誤登録として対象だけを取り消す改訂を追記する。"""
    return service.cancel_relation(actor.user_id, _tenant(actor), staff_id, relation_id)


@router.get("")
def list_relations(
    staff_id: str,
    actor: _AdminOrViewer,
    service: _Service,
    as_of: date,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[StaffRelationView, ...]:
    """指定日・記録時点の所属・配属を取得する。"""
    return service.list_relations(actor.user_id, _tenant(actor), staff_id, as_of, recorded_as_of)


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=_write)
def create_relation(
    staff_id: str, body: _Body, actor: _Admin, service: _Service
) -> StaffRelationView:
    """所属・配属を登録する。"""
    return service.add(actor.user_id, _tenant(actor), staff_id, _input(body))


@router.put("/{relation_id}", dependencies=_write)
def correct_relation(
    staff_id: str, relation_id: str, body: _Body, actor: _Admin, service: _Service
) -> StaffRelationView:
    """既存の記録を訂正する。"""
    return service.correct(actor.user_id, _tenant(actor), staff_id, relation_id, _input(body))


@router.post("/{relation_id}/end", dependencies=_write)
def end_relation(
    staff_id: str, relation_id: str, body: StaffRelationEndRequest, actor: _Admin, service: _Service
) -> StaffRelationView:
    """既存の所属・配属を終了する。"""
    return service.end(actor.user_id, _tenant(actor), staff_id, relation_id, body.end_date)


@router.post("/{relation_id}/change", status_code=status.HTTP_201_CREATED, dependencies=_write)
def change_relation(
    staff_id: str, relation_id: str, body: _Body, actor: _Admin, service: _Service
) -> StaffRelationView:
    """旧期間を閉じ、新しい所属・配属に切り替える。"""
    return service.change(actor.user_id, _tenant(actor), staff_id, relation_id, _input(body))
