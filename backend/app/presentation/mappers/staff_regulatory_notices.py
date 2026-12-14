"""薬剤師異動届出の公開契約と API 入出力の変換。"""

from app.application.staff.contracts import (
    DraftPharmacistNoticeInput,
    ListPharmacistNoticesQuery,
    PharmacistNoticeItem,
    ReturnPharmacistNoticeInput,
    SubmitPharmacistNoticeInput,
)
from app.presentation.dto.staff_regulatory_notices import (
    DraftPharmacistNoticeRequest,
    PharmacistNoticeListResponse,
    PharmacistNoticeResponse,
    ReturnPharmacistNoticeRequest,
    SubmitPharmacistNoticeRequest,
)


def to_draft_input(body: DraftPharmacistNoticeRequest) -> DraftPharmacistNoticeInput:
    """届出下書きリクエストを公開入力契約へ変換する。"""
    return DraftPharmacistNoticeInput(
        staff_id=body.staff_id,
        store_id=body.store_id,
        movement_kind=body.movement_kind,  # type: ignore[arg-type]
        recipient_kind=body.recipient_kind,  # type: ignore[arg-type]
        recipient=body.recipient,
        effective_date=body.effective_date,
        submission_deadline=body.submission_deadline,
        submission_copy_refs=tuple(body.submission_copy_refs),
    )


def to_submit_input(body: SubmitPharmacistNoticeRequest) -> SubmitPharmacistNoticeInput:
    """届出提出リクエストを公開入力契約へ変換する。"""
    return SubmitPharmacistNoticeInput(
        submission_copy_refs=(
            tuple(body.submission_copy_refs) if body.submission_copy_refs is not None else None
        ),
    )


def to_return_input(body: ReturnPharmacistNoticeRequest) -> ReturnPharmacistNoticeInput:
    """届出差戻しリクエストを公開入力契約へ変換する。"""
    return ReturnPharmacistNoticeInput(return_reason=body.return_reason)


def to_notice_response(item: PharmacistNoticeItem) -> PharmacistNoticeResponse:
    """届出の公開結果を API レスポンスへ変換する。"""
    return PharmacistNoticeResponse(
        id=item.id,
        staff_id=item.staff_id,
        store_id=item.store_id,
        movement_kind=item.movement_kind,
        recipient_kind=item.recipient_kind,
        recipient=item.recipient,
        effective_date=item.effective_date,
        submission_deadline=item.submission_deadline,
        status=item.status,
        submission_copy_refs=list(item.submission_copy_refs),
        submitted_at=item.submitted_at,  # type: ignore[arg-type]
        accepted_at=item.accepted_at,  # type: ignore[arg-type]
        returned_at=item.returned_at,  # type: ignore[arg-type]
        return_reason=item.return_reason,
        history=list(item.history),
        is_accepted=item.is_accepted,
    )


def to_notice_list_response(
    items: tuple[PharmacistNoticeItem, ...],
) -> PharmacistNoticeListResponse:
    """届出履歴を一覧レスポンスへ変換する。"""
    return PharmacistNoticeListResponse(
        items=[to_notice_response(item) for item in items],
        total=len(items),
    )


def to_notice_list_query(
    store_id: str | None,
    staff_id: str | None,
    movement_kind: str | None,
    recipient_kind: str | None,
    status: str | None,
) -> ListPharmacistNoticesQuery:
    """一覧の絞込条件を公開入力契約へ変換する。"""
    return ListPharmacistNoticesQuery(
        store_id=store_id,
        staff_id=staff_id,
        movement_kind=movement_kind,  # type: ignore[arg-type]
        recipient_kind=recipient_kind,  # type: ignore[arg-type]
        status=status,  # type: ignore[arg-type]
    )
