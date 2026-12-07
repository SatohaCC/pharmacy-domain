"""店舗別の常勤換算 API。"""

from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictInt, StringConstraints

from app.application.staff.contracts import StaffFteInput, StaffFtePort, StaffFteResult
from app.presentation.dependencies import verify_csrf_origin
from app.presentation.dto.error import ErrorResponse
from app.presentation.routes.staff import _AdminOrViewer, _tenant
from app.presentation.routes.staff_attendance import WorkSpanRequest

_RuleLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class StaffFteRequest(BaseModel):
    """制度版の分母・丸めと対象期間を指定する。"""

    model_config = ConfigDict(extra="forbid")
    purpose: _RuleLabel
    rule_version: _RuleLabel
    period: WorkSpanRequest
    denominator_hours: Decimal = Field(gt=0, max_digits=12, decimal_places=6)
    decimal_places: StrictInt = Field(ge=0, le=6)
    rounding: Literal["down", "half_up", "up"]
    recorded_as_of: AwareDatetime | None = None
    qualification_kinds: tuple[_RuleLabel, ...] = ()

    def to_input(self) -> StaffFteInput:
        """制度版と期間を集計の公開契約に変換する。"""
        return StaffFteInput(
            self.purpose,
            self.rule_version,
            self.period.to_input(),
            self.denominator_hours,
            self.decimal_places,
            self.rounding,
            self.recorded_as_of,
            tuple(dict.fromkeys(self.qualification_kinds)),
        )


def _service(request: Request) -> StaffFtePort:
    service: StaffFtePort = request.app.state.staff_fte_service
    return service


_Service = Annotated[StaffFtePort, Depends(_service)]
router = APIRouter(
    prefix="/api/tenant/stores/{store_id}/full-time-equivalents",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@router.post("", dependencies=[Depends(verify_csrf_origin)])
def calculate_fte(
    store_id: str,
    actor: _AdminOrViewer,
    service: _Service,
    body: StaffFteRequest,
) -> StaffFteResult:
    """店舗の常勤換算と根拠になった勤務実績を返す。"""
    return service.calculate(actor.user_id, _tenant(actor), store_id, body.to_input())
