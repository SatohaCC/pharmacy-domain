"""施設基準の公開契約と API 入出力の変換。"""

from app.application.facility_compliance.contracts import (
    AssessComplianceInput,
    ComplianceAssessmentItem,
    DraftNotificationInput,
    ExternalSummaryItem,
    ListFacilityStandardsQuery,
    NotificationItem,
    RegisterExternalSummaryInput,
    SubmitNotificationInput,
)
from app.presentation.dto.facility_standards import (
    AssessComplianceRequest,
    ComplianceAssessmentListResponse,
    ComplianceAssessmentResponse,
    DraftNotificationRequest,
    ExternalSummaryResponse,
    NotificationListResponse,
    NotificationResponse,
    RegisterExternalSummaryRequest,
    SubmitNotificationRequest,
)


def to_register_summary_input(
    body: RegisterExternalSummaryRequest,
) -> RegisterExternalSummaryInput:
    """サマリー登録リクエストを公開入力契約へ変換する。"""
    return RegisterExternalSummaryInput(
        store_id=body.store_id,
        target_period_start=body.target_period_start,
        target_period_end=body.target_period_end,
        source_note=body.source_note,
        summary_values=tuple(body.summary_values),
    )


def to_summary_response(item: ExternalSummaryItem) -> ExternalSummaryResponse:
    """サマリーの公開結果を API レスポンスへ変換する。"""
    return ExternalSummaryResponse(
        id=item.id,
        store_id=item.store_id,
        target_period_start=item.target_period_start,
        target_period_end=item.target_period_end,
        source_note=item.source_note,
        confirmed_at=item.confirmed_at,  # type: ignore[arg-type]
        summary_values=list(item.summary_values),
    )


def to_assess_input(body: AssessComplianceRequest) -> AssessComplianceInput:
    """評価実行リクエストを公開入力契約へ変換する。"""
    return AssessComplianceInput(
        store_id=body.store_id,
        requirement_version_id=body.requirement_version_id,
        standard_code=body.standard_code,
        assessed_by=body.assessed_by,
        reasons=tuple(body.reasons),
        evidence_refs=tuple(body.evidence_refs),
        external_summary_id=body.external_summary_id,
        group_assessment_id=body.group_assessment_id,
        verified_evidence_ids=tuple(body.verified_evidence_ids),
    )


def to_assessment_response(item: ComplianceAssessmentItem) -> ComplianceAssessmentResponse:
    """評価の公開結果を API レスポンスへ変換する。"""
    return ComplianceAssessmentResponse(
        id=item.id,
        store_id=item.store_id,
        requirement_version_id=item.requirement_version_id,
        result=item.result,
        assessed_at=item.assessed_at,  # type: ignore[arg-type]
        assessed_by=item.assessed_by,
        reasons=list(item.reasons),
        evidence_refs=list(item.evidence_refs),
        external_summary_id=item.external_summary_id,
        group_assessment_id=item.group_assessment_id,
        verified_evidence_ids=list(item.verified_evidence_ids),
        effective_for_billing=item.effective_for_billing,
    )


def to_assessment_list_response(
    items: tuple[ComplianceAssessmentItem, ...],
) -> ComplianceAssessmentListResponse:
    """評価履歴を一覧レスポンスへ変換する。"""
    return ComplianceAssessmentListResponse(
        items=[to_assessment_response(item) for item in items],
        total=len(items),
    )


def to_draft_input(body: DraftNotificationRequest) -> DraftNotificationInput:
    """届出下書きリクエストを公開入力契約へ変換する。"""
    return DraftNotificationInput(
        store_id=body.store_id,
        requirement_version_id=body.requirement_version_id,
        kind=body.kind,  # type: ignore[arg-type]
        assessment_id=body.assessment_id,
        evidence_refs=tuple(body.evidence_refs),
        applicable_from=body.applicable_from,
        applicable_to=body.applicable_to,
    )


def to_submit_input(body: SubmitNotificationRequest) -> SubmitNotificationInput:
    """届出提出リクエストを公開入力契約へ変換する。"""
    return SubmitNotificationInput(
        evidence_refs=tuple(body.evidence_refs) if body.evidence_refs is not None else None,
        assessment_id=body.assessment_id,
    )


def to_notification_response(item: NotificationItem) -> NotificationResponse:
    """届出の公開結果を API レスポンスへ変換する。"""
    return NotificationResponse(
        id=item.id,
        kind=item.kind,
        status=item.status,
        store_id=item.store_id,
        requirement_version_id=item.requirement_version_id,
        assessment_id=item.assessment_id,
        evidence_refs=list(item.evidence_refs),
        applicable_from=item.applicable_from,
        applicable_to=item.applicable_to,
        submitted_at=item.submitted_at,  # type: ignore[arg-type]
        confirmed_at=item.confirmed_at,  # type: ignore[arg-type]
        withdrawn_at=item.withdrawn_at,  # type: ignore[arg-type]
        history=list(item.history),
        effective_for_billing=item.effective_for_billing,
    )


def to_notification_list_response(
    items: tuple[NotificationItem, ...],
) -> NotificationListResponse:
    """届出履歴を一覧レスポンスへ変換する。"""
    return NotificationListResponse(
        items=[to_notification_response(item) for item in items],
        total=len(items),
    )


def to_list_query(
    store_id: str | None, requirement_version_id: str | None
) -> ListFacilityStandardsQuery:
    """一覧の絞込条件を公開入力契約へ変換する。"""
    return ListFacilityStandardsQuery(
        store_id=store_id, requirement_version_id=requirement_version_id
    )
