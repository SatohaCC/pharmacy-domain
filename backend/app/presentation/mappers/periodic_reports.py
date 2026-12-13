"""定期行政報告・医療安全点検の公開契約と API 入出力の変換。"""

from app.application.facility_compliance.contracts import (
    DraftPeriodicReportInput,
    InspectionItemInput,
    InspectionItemView,
    ListPeriodicReportsQuery,
    MedicalSafetyInspectionItemView,
    PeriodicReportItem,
    RecordInspectionInput,
    ReturnPeriodicReportInput,
    SubmitPeriodicReportInput,
)
from app.presentation.dto.periodic_reports import (
    DraftPeriodicReportRequest,
    InspectionItemResponse,
    MedicalSafetyInspectionListResponse,
    MedicalSafetyInspectionResponse,
    PeriodicReportListResponse,
    PeriodicReportResponse,
    RecordInspectionRequest,
    ReturnPeriodicReportRequest,
    SubmitPeriodicReportRequest,
)


def to_draft_input(body: DraftPeriodicReportRequest) -> DraftPeriodicReportInput:
    """報告下書きリクエストを公開入力契約へ変換する。"""
    return DraftPeriodicReportInput(
        store_id=body.store_id,
        kind=body.kind,  # type: ignore[arg-type]
        target_period_start=body.target_period_start,
        target_period_end=body.target_period_end,
        submission_deadline=body.submission_deadline,
        recipient=body.recipient,
        submission_copy_refs=tuple(body.submission_copy_refs),
    )


def to_submit_input(body: SubmitPeriodicReportRequest) -> SubmitPeriodicReportInput:
    """報告提出リクエストを公開入力契約へ変換する。"""
    return SubmitPeriodicReportInput(
        submission_copy_refs=(
            tuple(body.submission_copy_refs) if body.submission_copy_refs is not None else None
        ),
    )


def to_return_input(body: ReturnPeriodicReportRequest) -> ReturnPeriodicReportInput:
    """報告差戻しリクエストを公開入力契約へ変換する。"""
    return ReturnPeriodicReportInput(return_reason=body.return_reason)


def to_report_response(item: PeriodicReportItem) -> PeriodicReportResponse:
    """報告の公開結果を API レスポンスへ変換する。"""
    return PeriodicReportResponse(
        id=item.id,
        kind=item.kind,
        status=item.status,
        store_id=item.store_id,
        target_period_start=item.target_period_start,
        target_period_end=item.target_period_end,
        submission_deadline=item.submission_deadline,
        recipient=item.recipient,
        submission_copy_refs=list(item.submission_copy_refs),
        submitted_at=item.submitted_at,  # type: ignore[arg-type]
        accepted_at=item.accepted_at,  # type: ignore[arg-type]
        returned_at=item.returned_at,  # type: ignore[arg-type]
        return_reason=item.return_reason,
        history=list(item.history),
        is_accepted=item.is_accepted,
    )


def to_report_list_response(
    items: tuple[PeriodicReportItem, ...],
) -> PeriodicReportListResponse:
    """報告履歴を一覧レスポンスへ変換する。"""
    return PeriodicReportListResponse(
        items=[to_report_response(item) for item in items],
        total=len(items),
    )


def to_report_list_query(
    store_id: str | None, kind: str | None, status: str | None
) -> ListPeriodicReportsQuery:
    """一覧の絞込条件を公開入力契約へ変換する。"""
    return ListPeriodicReportsQuery(
        store_id=store_id,
        kind=kind,  # type: ignore[arg-type]
        status=status,  # type: ignore[arg-type]
    )


def to_record_inspection_input(body: RecordInspectionRequest) -> RecordInspectionInput:
    """点検記録リクエストを公開入力契約へ変換する。"""
    return RecordInspectionInput(
        store_id=body.store_id,
        target_period_start=body.target_period_start,
        target_period_end=body.target_period_end,
        guideline_ref=body.guideline_ref,
        items=tuple(
            InspectionItemInput(
                item_code=item.item_code,
                item_name=item.item_name,
                result=item.result,  # type: ignore[arg-type]
                note=item.note,
            )
            for item in body.items
        ),
        procedure_refs=tuple(body.procedure_refs),
        findings=tuple(body.findings),
        inspected_by=body.inspected_by,
    )


def _to_inspection_item_response(item: InspectionItemView) -> InspectionItemResponse:
    """点検項目の公開結果を API レスポンスへ変換する。"""
    return InspectionItemResponse(
        item_code=item.item_code,
        item_name=item.item_name,
        result=item.result,
        note=item.note,
    )


def to_inspection_response(
    item: MedicalSafetyInspectionItemView,
) -> MedicalSafetyInspectionResponse:
    """点検記録の公開結果を API レスポンスへ変換する。"""
    return MedicalSafetyInspectionResponse(
        id=item.id,
        store_id=item.store_id,
        target_period_start=item.target_period_start,
        target_period_end=item.target_period_end,
        inspected_at=item.inspected_at,  # type: ignore[arg-type]
        inspected_by=item.inspected_by,
        guideline_ref=item.guideline_ref,
        procedure_refs=list(item.procedure_refs),
        findings=list(item.findings),
        items=[_to_inspection_item_response(entry) for entry in item.items],
        has_non_compliance=item.has_non_compliance,
    )


def to_inspection_list_response(
    items: tuple[MedicalSafetyInspectionItemView, ...],
) -> MedicalSafetyInspectionListResponse:
    """点検記録履歴を一覧レスポンスへ変換する。"""
    return MedicalSafetyInspectionListResponse(
        items=[to_inspection_response(item) for item in items],
        total=len(items),
    )
