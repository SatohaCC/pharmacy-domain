"""同一グループ判定の公開契約と API 入出力の変換。"""

from app.application.facility_compliance.contracts import (
    ConfirmGroupAssessmentInput,
    FourPointSetView,
    GroupAssessmentItem,
)
from app.presentation.dto.group_assessments import (
    FourPointSetResponse,
    GroupAssessmentConfirmRequest,
    GroupAssessmentListResponse,
    GroupAssessmentResponse,
)


def to_confirm_input(
    body: GroupAssessmentConfirmRequest, *, recorded_by: str
) -> ConfirmGroupAssessmentInput:
    """確定リクエストを公開入力契約へ変換する。"""
    return ConfirmGroupAssessmentInput(
        regime_version=body.regime_version,
        basis_date=body.basis_date,
        target_corporation_ids=tuple(body.target_corporation_ids),
        evidence=body.evidence,
        recorded_by=recorded_by,
    )


def to_group_assessment_response(item: GroupAssessmentItem) -> GroupAssessmentResponse:
    """判定の公開結果を API レスポンスへ変換する。"""
    return GroupAssessmentResponse(
        id=item.id,
        regime_version=item.regime_version,
        basis_date=item.basis_date,
        target_corporation_ids=list(item.target_corporation_ids),
        member_corporation_ids=list(item.member_corporation_ids),
        status=item.status,
        created_at=item.created_at,  # type: ignore[arg-type]
        confirmed_at=item.confirmed_at,  # type: ignore[arg-type]
        confirmed_by=item.confirmed_by,
        evidence=item.evidence,
        recorded_by=item.recorded_by,
    )


def to_group_assessment_list_response(
    items: tuple[GroupAssessmentItem, ...],
) -> GroupAssessmentListResponse:
    """判定履歴を一覧レスポンスへ変換する。"""
    return GroupAssessmentListResponse(
        items=[to_group_assessment_response(item) for item in items],
        total=len(items),
    )


def to_four_point_set_response(view: FourPointSetView) -> FourPointSetResponse:
    """4点セットの公開結果を API レスポンスへ変換する。"""
    return FourPointSetResponse(
        store_id=view.store_id,
        as_of=view.as_of,
        recorded_as_of=view.recorded_as_of,  # type: ignore[arg-type]
        opener_corporation_id=view.opener_corporation_id,
        opener_corporation_name=view.opener_corporation_name,
        managing_pharmacist_staff_id=view.managing_pharmacist_staff_id,
        managing_pharmacist_name=view.managing_pharmacist_name,
        insurance_pharmacy_code=view.insurance_pharmacy_code,
        confirmed_facility_standards=list(view.confirmed_facility_standards),
    )
