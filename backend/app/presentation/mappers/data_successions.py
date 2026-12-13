"""データ承継 DTO とアプリケーション契約の明示的な相互変換。"""

from app.application.corporate.contracts import (
    ApproveSuccessionInput,
    ExecuteSuccessionInput,
    InitiateSuccessionInput,
    ListSuccessionsQuery,
    RecordSuccessionCopyInput,
    SuccessionItem,
)
from app.presentation.dto.data_successions import (
    SuccessionApproveRequest,
    SuccessionCopyRequest,
    SuccessionExecuteRequest,
    SuccessionInitiateRequest,
    SuccessionListResponse,
    SuccessionResponse,
    SuccessionRetroactiveCheckResponse,
)


def to_initiate_input(
    dto: SuccessionInitiateRequest,
    *,
    recorded_by: str | None = None,
) -> InitiateSuccessionInput:
    """下書き作成リクエスト DTO をアプリケーション入力へ変換する。"""
    return InitiateSuccessionInput(
        kind=dto.kind,
        source_corporation_id=dto.source_corporation_id,
        target_corporation_id=dto.target_corporation_id,
        migration_date=dto.migration_date,
        store_id_continuity=dto.store_id_continuity,
        store_ids=tuple(dto.store_ids),
        record_types=tuple(dto.record_types),
        consent_policy=dto.consent_policy,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_approve_input(
    dto: SuccessionApproveRequest,
    *,
    recorded_by: str | None = None,
) -> ApproveSuccessionInput:
    """承認リクエスト DTO をアプリケーション入力へ変換する。"""
    return ApproveSuccessionInput(evidence=dto.evidence, recorded_by=recorded_by)


def to_execute_input(
    dto: SuccessionExecuteRequest,
    *,
    recorded_by: str | None = None,
) -> ExecuteSuccessionInput:
    """実行リクエスト DTO をアプリケーション入力へ変換する。"""
    return ExecuteSuccessionInput(
        idempotency_key=dto.idempotency_key,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_copy_input(dto: SuccessionCopyRequest) -> RecordSuccessionCopyInput:
    """コピー結果リクエスト DTO をアプリケーション入力へ変換する。"""
    return RecordSuccessionCopyInput(
        source_store_id=dto.source_store_id,
        target_store_id=dto.target_store_id,
    )


def to_succession_response(item: SuccessionItem) -> SuccessionResponse:
    """公開読取結果をレスポンス DTO へ変換する。"""
    return SuccessionResponse(
        id=item.id,
        kind=item.kind,
        source_corporation_id=item.source_corporation_id,
        target_corporation_id=item.target_corporation_id,
        migration_date=item.migration_date,
        store_id_continuity=item.store_id_continuity,
        store_ids=list(item.store_ids),
        record_types=list(item.record_types),
        consent_policy=item.consent_policy,
        status=item.status,
        approved_by=item.approved_by,
        approved_at=item.approved_at,
        executed_at=item.executed_at,
        idempotency_key=item.idempotency_key,
        copied_store_ids=list(item.copied_store_ids),
        pending_store_ids=list(item.pending_store_ids),
        id_mapping=[[source, target] for source, target in item.id_mapping],
        evidence=item.evidence,
        recorded_by=item.recorded_by,
    )


def to_succession_list_response(items: tuple[SuccessionItem, ...]) -> SuccessionListResponse:
    """承継履歴を一覧レスポンスへ変換する。"""
    return SuccessionListResponse(
        items=[to_succession_response(item) for item in items],
        total=len(items),
    )


def to_retroactive_check_response(allowed: bool) -> SuccessionRetroactiveCheckResponse:
    """遡及可否の判定結果をレスポンス DTO へ変換する。"""
    return SuccessionRetroactiveCheckResponse(allowed=allowed)


def to_list_successions_query(
    *,
    corporation_id: str | None = None,
    status: str | None = None,
) -> ListSuccessionsQuery:
    """一覧絞込条件をアプリケーションクエリへ変換する。"""
    return ListSuccessionsQuery(corporation_id=corporation_id, status=status)
