"""店舗運用情報の改訂・営業日時照会 API。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import AwareDatetime

from app.application.auth.contracts import AuthPrincipal
from app.application.store.contracts import (
    StoreContactData,
    StoreOperationCommandPort,
    StoreOperationInput,
    StoreOperationQueryPort,
)
from app.presentation.dependencies import (
    get_store_operation_commands,
    get_store_operation_queries,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.store_operations import (
    StoreBasicOperationsRequest,
    StoreDayHoursResponse,
    StoreOperationRequest,
    StoreOperationRevisionResponse,
    StoreOperationsResponse,
    StorePostingsRequestData,
    StoreScheduleRequestData,
)

router = APIRouter(
    prefix="/api/stores/{store_id}",
    tags=["stores"],
    dependencies=[Depends(require_vendor_user), Depends(verify_csrf_origin)],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)

_Commands = Annotated[StoreOperationCommandPort, Depends(get_store_operation_commands)]
_Queries = Annotated[StoreOperationQueryPort, Depends(get_store_operation_queries)]
_Vendor = Annotated[AuthPrincipal, Depends(require_vendor_user)]


@router.get("/operations")
def get_store_operations(
    store_id: str,
    queries: _Queries,
    as_of: date | None = None,
    recorded_as_of: AwareDatetime | None = None,
) -> StoreOperationsResponse:
    """効力日・記録時点を指定して連絡先、営業日時、掲示確認を取得する。"""
    result = queries.get_operations(store_id, as_of=as_of, recorded_as_of=recorded_as_of)
    return StoreOperationsResponse.model_validate(result)


@router.post(
    "/operations/basic",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorResponse}},
)
def record_basic_operations(
    store_id: str,
    body: StoreBasicOperationsRequest,
    commands: _Commands,
    principal: _Vendor,
) -> list[StoreOperationRevisionResponse]:
    """連絡先と営業日時をまとめて保存する。"""
    data: list[StoreOperationInput] = []
    if body.contact is not None:
        data.append(body.contact)
    if body.schedule is not None:
        data.append(body.schedule.to_input())
    revisions = commands.record_operations(
        store_id,
        tuple(data),
        valid_from=body.valid_from,
        evidence=body.evidence,
        recorded_by=principal.user_id,
    )
    return [StoreOperationRevisionResponse.model_validate(item) for item in revisions]


def _record[T](
    store_id: str,
    body: StoreOperationRequest[T],
    data: StoreOperationInput,
    commands: StoreOperationCommandPort,
    principal: AuthPrincipal,
) -> StoreOperationRevisionResponse:
    info = commands.record_operation(
        store_id,
        data,
        valid_from=body.valid_from,
        evidence=body.evidence,
        recorded_by=principal.user_id,
    )
    return StoreOperationRevisionResponse.model_validate(info)


@router.post(
    "/operations/contact",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorResponse}},
)
def record_store_contact(
    store_id: str,
    body: StoreOperationRequest[StoreContactData],
    commands: _Commands,
    principal: _Vendor,
) -> StoreOperationRevisionResponse:
    """店舗連絡先を指定日から適用する。省略した連絡手段は未登録になる。"""
    return _record(store_id, body, body.data, commands, principal)


@router.post(
    "/operations/schedule",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorResponse}},
)
def record_store_schedule(
    store_id: str,
    body: StoreOperationRequest[StoreScheduleRequestData],
    commands: _Commands,
    principal: _Vendor,
) -> StoreOperationRevisionResponse:
    """構造化営業日時の全体を指定日から適用する。曜日は ISO の月曜 1 から日曜 7。"""
    return _record(store_id, body, body.data.to_input(), commands, principal)


@router.post(
    "/operations/postings",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorResponse}},
)
def record_store_postings(
    store_id: str,
    body: StoreOperationRequest[StorePostingsRequestData],
    commands: _Commands,
    principal: _Vendor,
) -> StoreOperationRevisionResponse:
    """薬局内外の掲示と自局サイト掲載の確認内容を指定日から適用する。"""
    return _record(store_id, body, body.data.to_input(), commands, principal)


@router.get("/opening-hours")
def get_store_hours_on(
    store_id: str, on: date, queries: _Queries, recorded_as_of: AwareDatetime | None = None
) -> StoreDayHoursResponse | None:
    """指定日の営業時間を取得する。営業日時が未登録なら null を返す。"""
    result = queries.get_hours_on(store_id, on=on, recorded_as_of=recorded_as_of)
    return StoreDayHoursResponse.model_validate(result) if result is not None else None


@router.get("/opening-hours/status")
def classify_store_hours_at(
    store_id: str, at: AwareDatetime, queries: _Queries, recorded_as_of: AwareDatetime | None = None
) -> StoreDayHoursResponse | None:
    """指定日時を日本時間で判定する。営業日時が未登録なら null を返す。"""
    result = queries.classify_hours_at(store_id, at=at, recorded_as_of=recorded_as_of)
    return StoreDayHoursResponse.model_validate(result) if result is not None else None
