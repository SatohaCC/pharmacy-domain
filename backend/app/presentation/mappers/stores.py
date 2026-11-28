"""店舗 DTO とアプリケーション契約の明示的な相互変換。"""

from typing import cast

from app.application.store.contracts import (
    ChangeStoreBusinessStatusInput,
    ChangeStoreSystemInputStatusInput,
    ListStoresQuery,
    RegisterStoreInput,
    RenameStoreInput,
    StoreBusinessStatusLiteral,
    StoreHistoryItem,
    StoreItem,
    StoreListResult,
    StoreOperatorAssignmentItem,
    StoreSystemInputStatusLiteral,
    TransferStoreOperatorInput,
)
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
    StoreSystemInputStatusDto,
)


def to_register_store_input(
    dto: StoreCreateRequest, *, recorded_by: str | None = None
) -> RegisterStoreInput:
    """店舗登録リクエスト DTO をアプリケーション入力へ変換する。"""
    return RegisterStoreInput(
        name=dto.name,
        operator_corporation_id=dto.operator_corporation_id,
        business_status=dto.business_status,
        system_input_status=dto.system_input_status,
        effective_from=dto.effective_from,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_rename_store_input(
    dto: StoreRenameRequest, *, recorded_by: str | None = None
) -> RenameStoreInput:
    """店舗名称変更リクエスト DTO をアプリケーション入力へ変換する。"""
    return RenameStoreInput(
        name=dto.name,
        effective_date=dto.effective_date,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_change_business_status_input(
    dto: StoreBusinessStatusChangeRequest, *, recorded_by: str | None = None
) -> ChangeStoreBusinessStatusInput:
    """店舗営業状態変更リクエスト DTO をアプリケーション入力へ変換する。"""
    return ChangeStoreBusinessStatusInput(
        business_status=dto.business_status,
        effective_date=dto.effective_date,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_change_system_input_status_input(
    dto: StoreSystemInputStatusChangeRequest, *, recorded_by: str | None = None
) -> ChangeStoreSystemInputStatusInput:
    """店舗システム入力状態変更リクエスト DTO をアプリケーション入力へ変換する。"""
    return ChangeStoreSystemInputStatusInput(
        system_input_status=dto.system_input_status,
        effective_date=dto.effective_date,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_transfer_operator_input(
    dto: StoreOperatorTransferRequest, *, recorded_by: str | None = None
) -> TransferStoreOperatorInput:
    """開設者切替リクエスト DTO をアプリケーション入力へ変換する。"""
    return TransferStoreOperatorInput(
        operator_corporation_id=dto.operator_corporation_id,
        effective_date=dto.effective_date,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_list_stores_query(
    *,
    operator_corporation_id: str | None = None,
    business_status: StoreBusinessStatusDto | None = None,
    q: str | None = None,
) -> ListStoresQuery:
    """クエリパラメータを店舗検索入力へ変換する。"""
    cleaned_q = q.strip() if q is not None and q.strip() else None
    return ListStoresQuery(
        operator_corporation_id=operator_corporation_id,
        business_status=cast(StoreBusinessStatusLiteral | None, business_status),
        query=cleaned_q,
    )


def to_store_response(item: StoreItem) -> StoreResponse:
    """StoreItem を公開レスポンス DTO へ変換する。"""
    return StoreResponse(
        id=item.id,
        name=item.name,
        business_status=cast(StoreBusinessStatusDto, item.business_status),
        system_input_status=cast(StoreSystemInputStatusDto, item.system_input_status),
        created_at=item.created_at,
        updated_at=item.updated_at,
        current_operator_corporation_id=item.current_operator_corporation_id,
        valid_from=item.valid_from,
        valid_to=item.valid_to,
    )


def to_store_list_response(result: StoreListResult) -> StoreListResponse:
    """StoreListResult を一覧レスポンス DTO へ変換する。"""
    return StoreListResponse(
        items=[to_store_response(item) for item in result.items],
        total=result.total,
    )


def to_store_history_response(item: StoreHistoryItem) -> StoreHistoryResponse:
    """StoreHistoryItem を履歴レスポンス DTO へ変換する。"""
    return StoreHistoryResponse(
        store=to_store_response(item.store),
        valid_from=item.valid_from,
        valid_to=item.valid_to,
        recorded_at=item.recorded_at,
        kind=item.kind,
        evidence=item.evidence,
        recorded_by=item.recorded_by,
    )


def to_operator_assignment_response(
    item: StoreOperatorAssignmentItem,
) -> StoreOperatorAssignmentResponse:
    """StoreOperatorAssignmentItem を開設者関係レスポンス DTO へ変換する。"""
    return StoreOperatorAssignmentResponse(
        id=item.id,
        store_id=item.store_id,
        operator_corporation_id=item.operator_corporation_id,
        valid_from=item.valid_from,
        valid_to=item.valid_to,
        evidence=item.evidence,
        recorded_at=item.recorded_at,
        recorded_by=item.recorded_by,
    )


__all__ = [
    "StoreSystemInputStatusLiteral",
    "to_change_business_status_input",
    "to_change_system_input_status_input",
    "to_list_stores_query",
    "to_operator_assignment_response",
    "to_register_store_input",
    "to_rename_store_input",
    "to_store_history_response",
    "to_store_list_response",
    "to_store_response",
    "to_transfer_operator_input",
]
