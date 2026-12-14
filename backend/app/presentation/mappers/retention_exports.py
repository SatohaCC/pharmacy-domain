"""法定保存データ出力 DTO とアプリケーション契約の明示的な相互変換。"""

from app.application.corporate.contracts import (
    ApproveRetentionExportInput,
    ConfirmRestoreRetentionExportInput,
    CreateRetentionExportInput,
    ExportRetentionExportInput,
    HandoverRetentionExportInput,
    ListRetentionExportsQuery,
    ReceiveRetentionExportInput,
    RetentionExportItem,
)
from app.presentation.dto.retention_exports import (
    RetentionExportApproveRequest,
    RetentionExportCreateRequest,
    RetentionExportHandoverRequest,
    RetentionExportListResponse,
    RetentionExportOutputRequest,
    RetentionExportReceiveRequest,
    RetentionExportResponse,
    RetentionExportRestoreRequest,
)


def to_create_input(
    dto: RetentionExportCreateRequest,
    *,
    recorded_by: str | None = None,
) -> CreateRetentionExportInput:
    """作成リクエスト DTO をアプリケーション入力へ変換する。"""
    return CreateRetentionExportInput(
        corporation_id=dto.corporation_id,
        store_ids=tuple(dto.store_ids),
        record_types=tuple(dto.record_types),
        retention_until=dto.retention_until,
        custodian_name=dto.custodian_name,
        storage_contract_confirmed=dto.storage_contract_confirmed,
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_approve_input(
    dto: RetentionExportApproveRequest,
    *,
    recorded_by: str | None = None,
) -> ApproveRetentionExportInput:
    """承認リクエスト DTO をアプリケーション入力へ変換する。"""
    return ApproveRetentionExportInput(evidence=dto.evidence, recorded_by=recorded_by)


def to_export_input(
    dto: RetentionExportOutputRequest,
    *,
    recorded_by: str | None = None,
) -> ExportRetentionExportInput:
    """出力リクエスト DTO をアプリケーション入力へ変換する。"""
    counts: list[tuple[str, int]] = []
    for pair in dto.record_counts:
        if (
            len(pair) != 2
            or not isinstance(pair[0], str)
            or isinstance(pair[1], bool)
            or not isinstance(pair[1], int)
        ):
            from app.application.foundation.errors import ApplicationValidationError

            raise ApplicationValidationError(
                "出力件数は記録種別と件数の組で指定してください。",
                details={"field": "record_counts"},
            )
        counts.append((pair[0], pair[1]))
    return ExportRetentionExportInput(
        idempotency_key=dto.idempotency_key,
        record_counts=tuple(counts),
        evidence=dto.evidence,
        recorded_by=recorded_by,
    )


def to_handover_input(
    dto: RetentionExportHandoverRequest,
    *,
    recorded_by: str | None = None,
) -> HandoverRetentionExportInput:
    """引渡しリクエスト DTO をアプリケーション入力へ変換する。"""
    return HandoverRetentionExportInput(evidence=dto.evidence, recorded_by=recorded_by)


def to_receive_input(
    dto: RetentionExportReceiveRequest,
    *,
    recorded_by: str | None = None,
) -> ReceiveRetentionExportInput:
    """受領リクエスト DTO をアプリケーション入力へ変換する。"""
    return ReceiveRetentionExportInput(evidence=dto.evidence, recorded_by=recorded_by)


def to_restore_input(
    dto: RetentionExportRestoreRequest,
    *,
    recorded_by: str | None = None,
) -> ConfirmRestoreRetentionExportInput:
    """復元確認リクエスト DTO をアプリケーション入力へ変換する。"""
    return ConfirmRestoreRetentionExportInput(evidence=dto.evidence, recorded_by=recorded_by)


def to_retention_export_response(item: RetentionExportItem) -> RetentionExportResponse:
    """公開読取結果をレスポンス DTO へ変換する。"""
    return RetentionExportResponse(
        id=item.id,
        corporation_id=item.corporation_id,
        store_ids=list(item.store_ids),
        record_types=list(item.record_types),
        retention_until=item.retention_until,
        custodian_name=item.custodian_name,
        status=item.status,
        storage_contract_confirmed=item.storage_contract_confirmed,
        record_counts=[[record_type, count] for record_type, count in item.record_counts],
        approved_by=item.approved_by,
        approved_at=item.approved_at,
        exported_at=item.exported_at,
        idempotency_key=item.idempotency_key,
        handed_over_at=item.handed_over_at,
        received_by=item.received_by,
        received_at=item.received_at,
        restore_verified_by=item.restore_verified_by,
        restore_verified_at=item.restore_verified_at,
        evidence=item.evidence,
        recorded_by=item.recorded_by,
    )


def to_retention_export_list_response(
    items: tuple[RetentionExportItem, ...],
) -> RetentionExportListResponse:
    """出力履歴を一覧レスポンスへ変換する。"""
    return RetentionExportListResponse(
        items=[to_retention_export_response(item) for item in items],
        total=len(items),
    )


def to_list_exports_query(
    *,
    corporation_id: str | None = None,
    status: str | None = None,
) -> ListRetentionExportsQuery:
    """一覧絞込条件をアプリケーションクエリへ変換する。"""
    return ListRetentionExportsQuery(corporation_id=corporation_id, status=status)
