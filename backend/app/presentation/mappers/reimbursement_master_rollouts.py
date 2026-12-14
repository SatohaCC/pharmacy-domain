"""算定用マスタ配信の公開契約と API 入出力の変換。"""

from app.application.corporate.contracts import (
    ListReimbursementMasterRolloutsQuery,
    MarkStoreMasterApplicationAppliedInput,
    MarkStoreMasterApplicationFailedInput,
    RegisterReimbursementMasterRolloutInput,
    ReimbursementMasterKindLiteral,
    ReimbursementMasterRolloutItem,
    RetryStoreMasterApplicationInput,
    StoreMasterApplicationItem,
)
from app.presentation.dto.reimbursement_master_rollouts import (
    MarkStoreMasterApplicationAppliedRequest,
    MarkStoreMasterApplicationFailedRequest,
    RegisterReimbursementMasterRolloutRequest,
    ReimbursementMasterRolloutListResponse,
    ReimbursementMasterRolloutResponse,
    RetryStoreMasterApplicationRequest,
    StoreMasterApplicationResponse,
)


def to_register_input(
    body: RegisterReimbursementMasterRolloutRequest, *, recorded_by: str
) -> RegisterReimbursementMasterRolloutInput:
    """登録リクエストを公開入力契約へ変換する。"""
    return RegisterReimbursementMasterRolloutInput(
        kind=body.kind,  # type: ignore[arg-type]
        version=body.version,
        region=body.region,
        effective_date=body.effective_date,
        store_ids=tuple(body.store_ids),
        source_reference=body.source_reference,
        evidence=body.evidence,
        recorded_by=recorded_by,
    )


def to_applied_input(
    body: MarkStoreMasterApplicationAppliedRequest, *, recorded_by: str
) -> MarkStoreMasterApplicationAppliedInput:
    """適用済み記録リクエストを公開入力契約へ変換する。"""
    return MarkStoreMasterApplicationAppliedInput(
        applied_at=body.applied_at,
        evidence=body.evidence,
        recorded_by=recorded_by,
    )


def to_failed_input(
    body: MarkStoreMasterApplicationFailedRequest, *, recorded_by: str
) -> MarkStoreMasterApplicationFailedInput:
    """配信失敗記録リクエストを公開入力契約へ変換する。"""
    return MarkStoreMasterApplicationFailedInput(
        failure_reason=body.failure_reason,
        evidence=body.evidence,
        recorded_by=recorded_by,
    )


def to_retry_input(
    body: RetryStoreMasterApplicationRequest, *, recorded_by: str
) -> RetryStoreMasterApplicationInput:
    """再配信リクエストを公開入力契約へ変換する。"""
    return RetryStoreMasterApplicationInput(
        evidence=body.evidence,
        recorded_by=recorded_by,
    )


def to_list_query(
    *, kind: str | None, region: str | None, store_id: str | None
) -> ListReimbursementMasterRolloutsQuery:
    """一覧絞込を公開入力契約へ変換する。"""
    return ListReimbursementMasterRolloutsQuery(
        kind=kind,  # type: ignore[arg-type]
        region=region,
        store_id=store_id,
    )


def to_kind_value(kind: str | None) -> ReimbursementMasterKindLiteral | None:
    """一覧絞込の種別を公開入力契約へ変換する。"""
    return kind  # type: ignore[return-value]


def to_application_response(
    item: StoreMasterApplicationItem,
) -> StoreMasterApplicationResponse:
    """店舗別適用記録の公開結果を API レスポンスへ変換する。"""
    return StoreMasterApplicationResponse(
        id=item.id,
        rollout_id=item.rollout_id,
        store_id=item.store_id,
        corporation_id=item.corporation_id,
        status=item.status,
        failure_reason=item.failure_reason,
        applied_at=item.applied_at,  # type: ignore[arg-type]
        recorded_at=item.recorded_at,  # type: ignore[arg-type]
        recorded_by=item.recorded_by,
    )


def to_rollout_response(
    item: ReimbursementMasterRolloutItem,
) -> ReimbursementMasterRolloutResponse:
    """算定用マスタ配信版の公開結果を API レスポンスへ変換する。"""
    return ReimbursementMasterRolloutResponse(
        id=item.id,
        kind=item.kind,
        version=item.version,
        region=item.region,
        effective_date=item.effective_date,
        source_reference=item.source_reference,
        recorded_at=item.recorded_at,  # type: ignore[arg-type]
        recorded_by=item.recorded_by,
        evidence=item.evidence,
        store_applications=[to_application_response(app) for app in item.store_applications],
    )


def to_rollout_list_response(
    items: tuple[ReimbursementMasterRolloutItem, ...],
) -> ReimbursementMasterRolloutListResponse:
    """算定用マスタ配信版を一覧レスポンスへ変換する。"""
    return ReimbursementMasterRolloutListResponse(
        items=[to_rollout_response(item) for item in items],
        total=len(items),
    )
