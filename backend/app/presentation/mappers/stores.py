"""店舗 DTO とアプリケーション契約の明示的な相互変換。"""

from typing import cast

from app.application.store.contracts import (
    ChangeStoreBusinessStatusInput,
    ChangeStoreSystemInputStatusInput,
    EndStoreBrandInput,
    ListStoresQuery,
    RegisterStoreBrandInput,
    RegisterStoreInput,
    RegisterStoreLocationInput,
    RelocateStoreLocationInput,
    RenameStoreInput,
    StoreBrandAssignmentItem,
    StoreBusinessStatusLiteral,
    StoreCorporationPeriodItem,
    StoreHistoryItem,
    StoreItem,
    StoreListResult,
    StoreLocationItem,
    StoreSystemInputStatusLiteral,
    SwitchStoreBrandInput,
    TransferStoreCorporationInput,
    UpdateStoreLocationInput,
)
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
    StoreSystemInputStatusChangeRequest,
    StoreSystemInputStatusDto,
)


def to_register_store_input(
    dto: StoreCreateRequest, *, recorded_by: str | None = None
) -> RegisterStoreInput:
    """店舗登録リクエスト DTO をアプリケーション入力へ変換する。"""
    return RegisterStoreInput(
        name=dto.name,
        corporation_id=dto.corporation_id,
        business_status=dto.business_status,
        system_input_status=dto.system_input_status,
        effective_from=dto.effective_from,
        evidence=dto.evidence,
        recorded_by=recorded_by,
        brand_id=dto.brand_id,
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


def to_transfer_corporation_input(
    dto: StoreCorporationTransferRequest, *, recorded_by: str | None = None
) -> TransferStoreCorporationInput:
    """所属法人切替リクエスト DTO をアプリケーション入力へ変換する。"""
    return TransferStoreCorporationInput(
        corporation_id=dto.corporation_id,
        effective_date=dto.effective_date,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_list_stores_query(
    *,
    corporation_id: str | None = None,
    business_status: StoreBusinessStatusDto | None = None,
    q: str | None = None,
) -> ListStoresQuery:
    """クエリパラメータを店舗検索入力へ変換する。"""
    cleaned_q = q.strip() if q is not None and q.strip() else None
    return ListStoresQuery(
        corporation_id=corporation_id,
        business_status=cast(StoreBusinessStatusLiteral | None, business_status),
        query=cleaned_q,
    )


def to_store_response(item: StoreItem) -> StoreResponse:
    """StoreItem を公開レスポンス DTO へ変換する。"""
    return StoreResponse(
        id=item.id,
        corporation_id=item.corporation_id,
        name=item.name,
        business_status=cast(StoreBusinessStatusDto, item.business_status),
        system_input_status=cast(StoreSystemInputStatusDto, item.system_input_status),
        created_at=item.created_at,
        updated_at=item.updated_at,
        valid_from=item.valid_from,
        valid_to=item.valid_to,
        brand_name=item.brand_name,
        pharmacy_name=item.pharmacy_name,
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


def to_store_corporation_period_response(
    item: StoreCorporationPeriodItem,
) -> StoreCorporationPeriodResponse:
    """StoreCorporationPeriodItem を所属法人履歴レスポンス DTO へ変換する。"""
    return StoreCorporationPeriodResponse(
        store_id=item.store_id,
        corporation_id=item.corporation_id,
        valid_from=item.valid_from,
        valid_to=item.valid_to,
        evidence=item.evidence,
        recorded_at=item.recorded_at,
        recorded_by=item.recorded_by,
    )


def to_register_store_location_input(
    dto: StoreLocationCreateRequest, *, recorded_by: str | None = None
) -> RegisterStoreLocationInput:
    """物理拠点登録 DTO をアプリケーション入力へ変換する。"""
    return RegisterStoreLocationInput(
        address=dto.address,
        section=dto.section,
        latitude=dto.latitude,
        longitude=dto.longitude,
        has_privacy_counter=dto.has_privacy_counter,
        is_smoke_free_premises=dto.is_smoke_free_premises,
        is_independent_from_medical_institution=dto.is_independent_from_medical_institution,
        valid_from=dto.valid_from,
        valid_to=dto.valid_to,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_relocate_store_location_input(
    dto: StoreLocationRelocateRequest, *, recorded_by: str | None = None
) -> RelocateStoreLocationInput:
    """物理拠点移転 DTO をアプリケーション入力へ変換する。"""
    return RelocateStoreLocationInput(
        address=dto.address,
        section=dto.section,
        latitude=dto.latitude,
        longitude=dto.longitude,
        has_privacy_counter=dto.has_privacy_counter,
        is_smoke_free_premises=dto.is_smoke_free_premises,
        is_independent_from_medical_institution=dto.is_independent_from_medical_institution,
        effective_date=dto.effective_date,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_update_store_location_input(
    dto: StoreLocationUpdateRequest, *, recorded_by: str | None = None
) -> UpdateStoreLocationInput:
    """物理拠点更新 DTO をアプリケーション入力へ変換する。"""
    return UpdateStoreLocationInput(
        address=dto.address,
        section=dto.section,
        latitude=dto.latitude,
        longitude=dto.longitude,
        has_privacy_counter=dto.has_privacy_counter,
        is_smoke_free_premises=dto.is_smoke_free_premises,
        is_independent_from_medical_institution=dto.is_independent_from_medical_institution,
        provided_fields=frozenset(dto.model_fields_set),
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_store_location_response(item: StoreLocationItem) -> StoreLocationResponse:
    """StoreLocationItem を公開レスポンス DTO へ変換する。"""
    return StoreLocationResponse(
        id=item.id,
        store_id=item.store_id,
        address=item.address,
        section=item.section,
        latitude=item.latitude,
        longitude=item.longitude,
        has_privacy_counter=item.has_privacy_counter,
        is_smoke_free_premises=item.is_smoke_free_premises,
        is_independent_from_medical_institution=item.is_independent_from_medical_institution,
        valid_from=item.valid_from,
        valid_to=item.valid_to,
        evidence=item.evidence,
        recorded_at=item.recorded_at,
        recorded_by=item.recorded_by,
    )


def to_register_store_brand_input(
    dto: StoreBrandCreateRequest, *, recorded_by: str | None = None
) -> RegisterStoreBrandInput:
    """店舗屋号登録 DTO をアプリケーション入力へ変換する。"""
    return RegisterStoreBrandInput(
        brand_name=dto.brand_name,
        brand_id=dto.brand_id,
        valid_from=dto.valid_from,
        valid_to=dto.valid_to,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_switch_store_brand_input(
    dto: StoreBrandSwitchRequest, *, recorded_by: str | None = None
) -> SwitchStoreBrandInput:
    """店舗屋号切替 DTO をアプリケーション入力へ変換する。"""
    return SwitchStoreBrandInput(
        brand_name=dto.brand_name,
        brand_id=dto.brand_id,
        effective_date=dto.effective_date,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_end_store_brand_input(
    dto: StoreBrandEndRequest, *, recorded_by: str | None = None
) -> EndStoreBrandInput:
    """店舗屋号終了 DTO をアプリケーション入力へ変換する。"""
    return EndStoreBrandInput(
        valid_to=dto.valid_to,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_store_brand_response(item: StoreBrandAssignmentItem) -> StoreBrandAssignmentResponse:
    """StoreBrandAssignmentItem を公開レスポンス DTO へ変換する。"""
    return StoreBrandAssignmentResponse(
        id=item.id,
        store_id=item.store_id,
        brand_name=item.brand_name,
        catalog_brand_id=item.catalog_brand_id,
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
    "to_end_store_brand_input",
    "to_list_stores_query",
    "to_register_store_brand_input",
    "to_register_store_input",
    "to_register_store_location_input",
    "to_relocate_store_location_input",
    "to_rename_store_input",
    "to_store_brand_response",
    "to_store_corporation_period_response",
    "to_store_history_response",
    "to_store_list_response",
    "to_store_location_response",
    "to_store_response",
    "to_switch_store_brand_input",
    "to_transfer_corporation_input",
    "to_update_store_location_input",
]
