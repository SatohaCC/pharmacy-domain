"""法人管理者による共通 CSV 取込 API。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.application.staff.contracts import StaffWorkImportPort, WorkImportInput, WorkImportResult
from app.presentation.dependencies import verify_csrf_origin
from app.presentation.dto.error import ErrorResponse
from app.presentation.routes.staff import _Admin, _tenant


class WorkImportRequest(BaseModel):
    """取込元の名前空間、共通 CSV、法人内のコード対応を指定する。"""

    model_config = ConfigDict(extra="forbid")
    source: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    csv_text: str = Field(min_length=1, max_length=524_288, repr=False)
    staff_map: dict[str, str] = Field(max_length=1000, repr=False)
    store_map: dict[str, str] = Field(max_length=1000, repr=False)

    @field_validator("staff_map", "store_map", mode="before")
    @classmethod
    def validate_codes(cls, value: object) -> object:
        """外部コードを検証エラーのパスに含めない。"""
        if not isinstance(value, dict) or any(
            not isinstance(target, str) for target in value.values()
        ):
            raise ValueError("外部コードと対応先 ID の対応表を指定してください。")
        return value


def _service(request: Request) -> StaffWorkImportPort:
    service: StaffWorkImportPort = request.app.state.staff_work_import_service
    return service


_Service = Annotated[StaffWorkImportPort, Depends(_service)]
router = APIRouter(
    prefix="/api/tenant/work-record-imports",
    tags=["staff"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 409, 422)},
)


@router.post("", dependencies=[Depends(verify_csrf_origin)])
def import_work_records(
    actor: _Admin, service: _Service, body: WorkImportRequest
) -> WorkImportResult:
    """共通 CSV を一括検証し、未確認の実績として保存する。"""
    return service.run(
        actor.user_id,
        _tenant(actor),
        WorkImportInput(body.source, body.csv_text, body.staff_map, body.store_map),
    )
