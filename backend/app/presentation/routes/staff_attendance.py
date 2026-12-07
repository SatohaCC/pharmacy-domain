"""法人管理者の勤務予定・実績管理 API。"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool

from app.application.staff.contracts import (
    StaffAttendancePort,
    WorkRecordInput,
    WorkRecordView,
    WorkSpanData,
)
from app.presentation.dependencies import verify_csrf_origin
from app.presentation.dto.error import ErrorResponse
from app.presentation.routes.staff import _Admin, _AdminOrViewer, _tenant


class WorkSpanRequest(BaseModel):
    """開始・終了日時には UTC オフセットを必須とする。"""

    model_config = ConfigDict(extra="forbid")
    start: AwareDatetime
    end: AwareDatetime

    def to_input(self) -> WorkSpanData:
        """時間範囲の公開契約に変換する。"""
        return WorkSpanData(self.start, self.end)


class WorkRecordRequest(BaseModel):
    """勤務予定または実績を登録する。"""

    model_config = ConfigDict(extra="forbid")
    store_id: str
    kind: Literal["planned", "actual"]
    span: WorkSpanRequest
    breaks: tuple[WorkSpanRequest, ...] = ()
    confirmed: StrictBool = False

    def to_input(self) -> WorkRecordInput:
        """勤務の公開契約に変換する。"""
        return WorkRecordInput(
            self.store_id,
            self.kind,
            self.span.to_input(),
            tuple(item.to_input() for item in self.breaks),
            self.confirmed,
        )


class CorrectWorkRecordRequest(WorkRecordRequest):
    """勤務の訂正時には理由が必要。"""

    confirmed: StrictBool
    correction_reason: str = Field(min_length=1, max_length=500)


class ConfirmWorkRecordsRequest(BaseModel):
    """一括確認対象の勤務実績 ID 一覧を指定する。"""

    model_config = ConfigDict(extra="forbid")
    work_ids: tuple[str, ...] = Field(min_length=1, max_length=200)


def _service(request: Request) -> StaffAttendancePort:
    service: StaffAttendancePort = request.app.state.staff_attendance_service
    return service


_Service = Annotated[StaffAttendancePort, Depends(_service)]
router = APIRouter(
    prefix="/api/tenant/staff/{staff_id}/work-records",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@router.get("")
def list_work_records(
    staff_id: str,
    actor: _AdminOrViewer,
    service: _Service,
    recorded_as_of: AwareDatetime | None = None,
) -> tuple[WorkRecordView, ...]:
    """指定時点における勤務の最新改訂を取得する。"""
    return service.current(actor.user_id, _tenant(actor), staff_id, recorded_as_of)


@router.get("/{work_id}/history")
def work_history(
    staff_id: str,
    work_id: str,
    actor: _AdminOrViewer,
    service: _Service,
) -> tuple[WorkRecordView, ...]:
    """訂正前の記録と訂正理由を取得する。"""
    return service.history(actor.user_id, _tenant(actor), staff_id, work_id)


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_csrf_origin)])
def add_work(
    staff_id: str,
    actor: _Admin,
    service: _Service,
    body: WorkRecordRequest,
) -> WorkRecordView:
    """勤務予定または実績を入力する。"""
    return service.save(actor.user_id, _tenant(actor), staff_id, None, body.to_input(), None)


@router.put("/{work_id}", dependencies=[Depends(verify_csrf_origin)])
def correct_work(
    staff_id: str,
    work_id: str,
    actor: _Admin,
    service: _Service,
    body: CorrectWorkRecordRequest,
) -> WorkRecordView:
    """勤務の新しい版を追加する。"""
    return service.save(
        actor.user_id, _tenant(actor), staff_id, work_id, body.to_input(), body.correction_reason
    )


@router.post("/confirm", dependencies=[Depends(verify_csrf_origin)])
def confirm_works(
    staff_id: str,
    actor: _Admin,
    service: _Service,
    body: ConfirmWorkRecordsRequest,
) -> tuple[WorkRecordView, ...]:
    """複数の未確認勤務実績を訂正理由なしで一括確認済みにする。"""
    return service.confirm_many(actor.user_id, _tenant(actor), staff_id, body.work_ids)


@router.post("/{work_id}/confirm", dependencies=[Depends(verify_csrf_origin)])
def confirm_work(
    staff_id: str,
    work_id: str,
    actor: _Admin,
    service: _Service,
) -> WorkRecordView:
    """未確認の勤務実績を訂正理由なしで確認済みにする。"""
    return service.confirm(actor.user_id, _tenant(actor), staff_id, work_id)
