"""店舗 API 用ルーター。入力変換と Command / Query 委譲のみを担う。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import AwareDatetime

from app.application.auth.contracts import AuthPrincipal
from app.application.foundation.errors import ApplicationValidationError
from app.application.store.contracts import StoreCommandPort, StoreQueryPort
from app.presentation.dependencies import (
    get_store_commands,
    get_store_queries,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.stores import (
    StoreBusinessStatusChangeRequest,
    StoreBusinessStatusDto,
    StoreCreateRequest,
    StoreHistoryResponse,
    StoreListResponse,
    StoreOperatorAssignmentResponse,
    StoreOperatorTransferRequest,
    StoreRenameRequest,
    StoreResponse,
    StoreSystemInputStatusChangeRequest,
)
from app.presentation.mappers.stores import (
    to_change_business_status_input,
    to_change_system_input_status_input,
    to_list_stores_query,
    to_operator_assignment_response,
    to_register_store_input,
    to_rename_store_input,
    to_store_history_response,
    to_store_list_response,
    to_store_response,
    to_transfer_operator_input,
)

router = APIRouter(
    prefix="/api/stores",
    tags=["stores"],
    dependencies=[Depends(require_vendor_user), Depends(verify_csrf_origin)],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
    },
)


@router.get("", response_model=StoreListResponse)
def list_stores(
    queries: Annotated[StoreQueryPort, Depends(get_store_queries)],
    operator_corporation_id: str | None = None,
    business_status: StoreBusinessStatusDto | None = None,
    q: str | None = None,
) -> StoreListResponse:
    """条件に一致する店舗一覧を返す。"""
    result = queries.list_stores(
        to_list_stores_query(
            operator_corporation_id=operator_corporation_id,
            business_status=business_status,
            q=q,
        )
    )
    return to_store_list_response(result)


@router.post(
    "",
    response_model=StoreResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def register_store(
    payload: StoreCreateRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[StoreCommandPort, Depends(get_store_commands)],
) -> StoreResponse:
    """店舗を新規開設または過去店舗として登録する。"""
    created = commands.register_store(
        to_register_store_input(payload, recorded_by=principal.user_id)
    )
    return to_store_response(created)


@router.get(
    "/{store_id}",
    response_model=StoreResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def get_store(
    store_id: str,
    queries: Annotated[StoreQueryPort, Depends(get_store_queries)],
    as_of: date | None = None,
    recorded_as_of: AwareDatetime | None = None,
) -> StoreResponse:
    """指定 ID の店舗の現在状態、または指定日に把握していた状態を取得する。"""
    if as_of is not None:
        record = queries.get_store_at(store_id, as_of, recorded_as_of)
        return to_store_response(record.store)
    if recorded_as_of is not None:
        raise ApplicationValidationError("記録日時の指定には as_of も必要です。")
    return to_store_response(queries.get_store(store_id))


@router.patch(
    "/{store_id}/name",
    response_model=StoreResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def rename_store(
    store_id: str,
    payload: StoreRenameRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[StoreCommandPort, Depends(get_store_commands)],
) -> StoreResponse:
    """指定 ID の店舗名を変更する。"""
    updated = commands.rename_store(
        store_id, to_rename_store_input(payload, recorded_by=principal.user_id)
    )
    return to_store_response(updated)


@router.patch(
    "/{store_id}/business-status",
    response_model=StoreResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def change_store_business_status(
    store_id: str,
    payload: StoreBusinessStatusChangeRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[StoreCommandPort, Depends(get_store_commands)],
) -> StoreResponse:
    """指定 ID の店舗の営業状態を変更する。"""
    updated = commands.change_business_status(
        store_id, to_change_business_status_input(payload, recorded_by=principal.user_id)
    )
    return to_store_response(updated)


@router.patch(
    "/{store_id}/system-input-status",
    response_model=StoreResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def change_store_system_input_status(
    store_id: str,
    payload: StoreSystemInputStatusChangeRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[StoreCommandPort, Depends(get_store_commands)],
) -> StoreResponse:
    """指定 ID の店舗のシステム入力状態を変更する。"""
    updated = commands.change_system_input_status(
        store_id, to_change_system_input_status_input(payload, recorded_by=principal.user_id)
    )
    return to_store_response(updated)


@router.get(
    "/{store_id}/history",
    response_model=list[StoreHistoryResponse],
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def list_store_history(
    store_id: str,
    queries: Annotated[StoreQueryPort, Depends(get_store_queries)],
) -> list[StoreHistoryResponse]:
    """店舗の変更履歴を追記順に取得する。"""
    return [to_store_history_response(item) for item in queries.list_history(store_id)]


@router.get(
    "/{store_id}/operators",
    response_model=list[StoreOperatorAssignmentResponse],
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def list_store_operators(
    store_id: str,
    queries: Annotated[StoreQueryPort, Depends(get_store_queries)],
    as_of: date | None = None,
    recorded_as_of: AwareDatetime | None = None,
) -> list[StoreOperatorAssignmentResponse]:
    """店舗の開設者履歴一覧（as_of / recorded_as_of 指定可）を取得する。"""
    return [
        to_operator_assignment_response(item)
        for item in queries.list_operator_assignments(
            store_id, as_of=as_of, recorded_as_of=recorded_as_of
        )
    ]


@router.post(
    "/{store_id}/operators/transfer",
    response_model=StoreOperatorAssignmentResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def transfer_store_operator(
    store_id: str,
    payload: StoreOperatorTransferRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[StoreCommandPort, Depends(get_store_commands)],
) -> StoreOperatorAssignmentResponse:
    """店舗の開設者法人を切替日 D で切り替える。"""
    created = commands.transfer_operator(
        store_id, to_transfer_operator_input(payload, recorded_by=principal.user_id)
    )
    return to_operator_assignment_response(created)
