"""店舗 API 用ルーター。入力変換と Command / Query 委譲のみを担う。"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import AwareDatetime

from app.application.auth.contracts import AuthPrincipal
from app.application.foundation.errors import ApplicationValidationError
from app.application.store.contracts import (
    StoreBrandCommandPort,
    StoreBrandQueryPort,
    StoreCommandPort,
    StoreLocationCommandPort,
    StoreLocationQueryPort,
    StoreQueryPort,
    UpdateStoreSettingsInput,
)
from app.presentation.dependencies import (
    get_store_brand_commands,
    get_store_brand_queries,
    get_store_commands,
    get_store_location_commands,
    get_store_location_queries,
    get_store_queries,
    require_vendor_user,
    verify_csrf_origin,
)
from app.presentation.dto.error import ErrorResponse
from app.presentation.dto.stores import (
    StoreBrandAssignmentResponse,
    StoreBrandCreateRequest,
    StoreBrandEndRequest,
    StoreBrandSwitchRequest,
    StoreBusinessStatusChangeRequest,
    StoreBusinessStatusDto,
    StoreCorporationPeriodResponse,
    StoreCorporationTransferRequest,
    StoreCreateRequest,
    StoreHistoryResponse,
    StoreListResponse,
    StoreLocationCreateRequest,
    StoreLocationRelocateRequest,
    StoreLocationResponse,
    StoreLocationUpdateRequest,
    StoreRenameRequest,
    StoreResponse,
    StoreSettingsRequest,
    StoreSystemInputStatusChangeRequest,
)
from app.presentation.mappers.stores import (
    to_change_business_status_input,
    to_change_system_input_status_input,
    to_end_store_brand_input,
    to_list_stores_query,
    to_register_store_brand_input,
    to_register_store_input,
    to_register_store_location_input,
    to_relocate_store_location_input,
    to_rename_store_input,
    to_store_brand_response,
    to_store_corporation_period_response,
    to_store_history_response,
    to_store_list_response,
    to_store_location_response,
    to_store_response,
    to_switch_store_brand_input,
    to_transfer_corporation_input,
    to_update_store_location_input,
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
    corporation_id: str | None = None,
    business_status: StoreBusinessStatusDto | None = None,
    q: str | None = None,
) -> StoreListResponse:
    """条件に一致する店舗一覧を返す。"""
    result = queries.list_stores(
        to_list_stores_query(
            corporation_id=corporation_id,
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
    "/{store_id}/settings",
    response_model=StoreResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def update_store_settings(
    store_id: str,
    payload: StoreSettingsRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[StoreCommandPort, Depends(get_store_commands)],
) -> StoreResponse:
    """店舗名と状態の変更をまとめて保存する。"""
    updated = commands.update_settings(
        store_id,
        UpdateStoreSettingsInput(
            name=payload.name,
            business_status=payload.business_status,
            system_input_status=payload.system_input_status,
            evidence=payload.evidence,
            recorded_by=principal.user_id,
        ),
    )
    return to_store_response(updated)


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


@router.patch(
    "/{store_id}/corporation",
    response_model=StoreResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def transfer_store_corporation(
    store_id: str,
    payload: StoreCorporationTransferRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[StoreCommandPort, Depends(get_store_commands)],
) -> StoreResponse:
    """店舗の所属法人（開設者）を切替日 D で切り替える。"""
    updated = commands.transfer_corporation(
        store_id, to_transfer_corporation_input(payload, recorded_by=principal.user_id)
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
    "/{store_id}/corporations",
    response_model=list[StoreCorporationPeriodResponse],
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def list_store_corporations(
    store_id: str,
    queries: Annotated[StoreQueryPort, Depends(get_store_queries)],
    as_of: date | None = None,
    recorded_as_of: AwareDatetime | None = None,
) -> list[StoreCorporationPeriodResponse]:
    """店舗の所属法人（開設者）履歴一覧（as_of / recorded_as_of 指定可）を取得する。"""
    return [
        to_store_corporation_period_response(item)
        for item in queries.list_corporation_periods(
            store_id, as_of=as_of, recorded_as_of=recorded_as_of
        )
    ]


@router.get(
    "/{store_id}/locations",
    response_model=list[StoreLocationResponse],
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def list_store_locations(
    store_id: str,
    queries: Annotated[StoreLocationQueryPort, Depends(get_store_location_queries)],
    as_of: date | None = None,
    recorded_as_of: AwareDatetime | None = None,
) -> list[StoreLocationResponse]:
    """店舗の物理拠点一覧（有効日・記録時点絞り込み可）を取得する。"""
    return [
        to_store_location_response(item)
        for item in queries.list_locations(store_id, as_of=as_of, recorded_as_of=recorded_as_of)
    ]


@router.post(
    "/{store_id}/locations",
    response_model=StoreLocationResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def register_store_location(
    store_id: str,
    payload: StoreLocationCreateRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[StoreLocationCommandPort, Depends(get_store_location_commands)],
) -> StoreLocationResponse:
    """店舗の物理拠点を登録する。"""
    created = commands.register_location(
        store_id,
        to_register_store_location_input(payload, recorded_by=principal.user_id),
    )
    return to_store_location_response(created)


@router.post(
    "/{store_id}/locations/relocate",
    response_model=StoreLocationResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def relocate_store_location(
    store_id: str,
    payload: StoreLocationRelocateRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[StoreLocationCommandPort, Depends(get_store_location_commands)],
) -> StoreLocationResponse:
    """切替日 D で旧拠点を終了し、新しい物理拠点を開始する。"""
    relocated = commands.relocate_location(
        store_id,
        to_relocate_store_location_input(payload, recorded_by=principal.user_id),
    )
    return to_store_location_response(relocated)


@router.patch(
    "/{store_id}/locations/{location_id}",
    response_model=StoreLocationResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def update_store_location(
    store_id: str,
    location_id: str,
    payload: StoreLocationUpdateRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[StoreLocationCommandPort, Depends(get_store_location_commands)],
) -> StoreLocationResponse:
    """物理拠点の所在地詳細・設備・禁煙・独立性確認状態を更新する。"""
    updated = commands.update_location(
        store_id,
        location_id,
        to_update_store_location_input(payload, recorded_by=principal.user_id),
    )
    return to_store_location_response(updated)


@router.get(
    "/{store_id}/locations/{location_id}/history",
    response_model=list[StoreLocationResponse],
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def list_store_location_history(
    store_id: str,
    location_id: str,
    queries: Annotated[StoreLocationQueryPort, Depends(get_store_location_queries)],
) -> list[StoreLocationResponse]:
    """指定物理拠点の改訂履歴を記録日時昇順で取得する。"""
    return [
        to_store_location_response(item)
        for item in queries.list_location_history(store_id, location_id)
    ]


@router.get(
    "/{store_id}/brands",
    response_model=list[StoreBrandAssignmentResponse],
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def list_store_brands(
    store_id: str,
    queries: Annotated[StoreBrandQueryPort, Depends(get_store_brand_queries)],
    as_of: date | None = None,
    recorded_as_of: AwareDatetime | None = None,
) -> list[StoreBrandAssignmentResponse]:
    """店舗の屋号適用期間一覧（有効日・記録時点絞り込み可）を取得する。"""
    return [
        to_store_brand_response(item)
        for item in queries.list_brands(store_id, as_of=as_of, recorded_as_of=recorded_as_of)
    ]


@router.post(
    "/{store_id}/brands",
    response_model=StoreBrandAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def register_store_brand(
    store_id: str,
    payload: StoreBrandCreateRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[StoreBrandCommandPort, Depends(get_store_brand_commands)],
) -> StoreBrandAssignmentResponse:
    """店舗に屋号適用期間を登録する。"""
    created = commands.register_brand(
        store_id,
        to_register_store_brand_input(payload, recorded_by=principal.user_id),
    )
    return to_store_brand_response(created)


@router.post(
    "/{store_id}/brands/switch",
    response_model=StoreBrandAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def switch_store_brand(
    store_id: str,
    payload: StoreBrandSwitchRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[StoreBrandCommandPort, Depends(get_store_brand_commands)],
) -> StoreBrandAssignmentResponse:
    """切替日 D で旧屋号を終了し、新しい屋号を開始する。"""
    switched = commands.switch_brand(
        store_id,
        to_switch_store_brand_input(payload, recorded_by=principal.user_id),
    )
    return to_store_brand_response(switched)


@router.post(
    "/{store_id}/brands/{assignment_id}/end",
    response_model=StoreBrandAssignmentResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def end_store_brand(
    store_id: str,
    assignment_id: str,
    payload: StoreBrandEndRequest,
    principal: Annotated[AuthPrincipal, Depends(require_vendor_user)],
    commands: Annotated[StoreBrandCommandPort, Depends(get_store_brand_commands)],
) -> StoreBrandAssignmentResponse:
    """指定日で屋号の適用期間を終了する。"""
    ended = commands.end_brand(
        store_id,
        assignment_id,
        to_end_store_brand_input(payload, recorded_by=principal.user_id),
    )
    return to_store_brand_response(ended)


@router.get(
    "/{store_id}/brands/{assignment_id}/history",
    response_model=list[StoreBrandAssignmentResponse],
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def list_store_brand_history(
    store_id: str,
    assignment_id: str,
    queries: Annotated[StoreBrandQueryPort, Depends(get_store_brand_queries)],
) -> list[StoreBrandAssignmentResponse]:
    """指定屋号割当の改訂履歴を記録日時昇順で取得する。"""
    return [
        to_store_brand_response(item)
        for item in queries.list_brand_history(store_id, assignment_id)
    ]
