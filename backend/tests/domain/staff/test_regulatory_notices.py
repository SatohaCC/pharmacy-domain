"""薬剤師異動届出のドメイン単体テスト。"""

from datetime import date, datetime

import pytest

from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.entities import PharmacistRegulatoryNotice
from app.domain.staff.exceptions import InvalidPharmacistRegulatoryNoticeError
from app.domain.staff.identifiers import PharmacistRegulatoryNoticeId, StaffId
from app.domain.staff.value_objects import (
    PharmacistMovementKind,
    PharmacistNoticeRecipientKind,
    PharmacistNoticeStatus,
)
from app.domain.store.identifiers import StoreId


def _at(raw: str) -> AwareDatetime:
    return AwareDatetime(datetime.fromisoformat(raw))


def _draft(
    recipient_kind: PharmacistNoticeRecipientKind = PharmacistNoticeRecipientKind.REGIONAL_BUREAU,
) -> PharmacistRegulatoryNotice:
    return PharmacistRegulatoryNotice.draft(
        id=PharmacistRegulatoryNoticeId("notice-001"),
        staff_id=StaffId("staff-link-1"),
        store_id=StoreId("store-1"),
        movement_kind=PharmacistMovementKind.TRANSFER,
        recipient_kind=recipient_kind,
        recipient="地方厚生局",
        effective_date=date(2026, 4, 1),
        submission_deadline=date(2026, 4, 30),
        created_at=_at("2026-04-01T00:00:00+00:00"),
        submission_copy_refs=("copy-draft-1",),
    )


def test_submit_requires_submission_copy_and_freezes_it() -> None:
    """提出には提出控えが必要であり、提出後は直接変更できないことを検証する。"""
    # Act
    submitted = _draft().submit(
        submitted_at=_at("2026-04-10T00:00:00+00:00"),
        submission_copy_refs=("copy-final-1",),
    )

    # Assert
    assert submitted.status is PharmacistNoticeStatus.SUBMITTED
    assert submitted.submission_copy_refs == ("copy-final-1",)
    assert submitted.is_accepted() is False
    with pytest.raises(InvalidPharmacistRegulatoryNoticeError):
        submitted.submit(
            submitted_at=_at("2026-04-11T00:00:00+00:00"),
            submission_copy_refs=("copy-changed",),
        )

    with pytest.raises(InvalidPharmacistRegulatoryNoticeError):
        _draft().submit(
            submitted_at=_at("2026-04-10T00:00:00+00:00"),
            submission_copy_refs=(),
        )


def test_return_resubmit_and_accept_flow_per_recipient() -> None:
    """差戻し（理由必須）から再提出して受理する遷移を提出先ごとに独立して検証する。"""
    bureau = _draft().submit(submitted_at=_at("2026-04-10T00:00:00+00:00"))
    center = _draft(PharmacistNoticeRecipientKind.HEALTH_CENTER).submit(
        submitted_at=_at("2026-04-10T00:00:00+00:00")
    )

    with pytest.raises(InvalidPharmacistRegulatoryNoticeError):
        bureau.return_for_correction(
            returned_at=_at("2026-04-15T00:00:00+00:00"), return_reason=" "
        )

    returned = bureau.return_for_correction(
        returned_at=_at("2026-04-15T00:00:00+00:00"), return_reason="提出先の誤り"
    )
    assert returned.status is PharmacistNoticeStatus.RETURNED
    assert returned.is_accepted() is False
    # 別提出先の届出は差戻しの影響を受けない。
    assert center.status is PharmacistNoticeStatus.SUBMITTED

    resubmitted = returned.submit(
        submitted_at=_at("2026-04-20T00:00:00+00:00"),
        submission_copy_refs=("copy-fixed-2",),
    )
    assert resubmitted.history == ("submitted", "returned", "resubmitted")
    assert resubmitted.movement_key == ("staff-link-1", "transfer", "2026-04-01")

    accepted = resubmitted.accept(accepted_at=_at("2026-04-25T00:00:00+00:00"))
    assert accepted.status is PharmacistNoticeStatus.ACCEPTED
    assert accepted.is_accepted() is True
    assert accepted.history == ("submitted", "returned", "resubmitted", "accepted")


def test_deadline_before_effective_date_and_double_submit_are_rejected() -> None:
    """提出期限の逆転と二重提出・受理済みへの差戻しを拒否することを検証する。"""
    with pytest.raises(InvalidPharmacistRegulatoryNoticeError):
        PharmacistRegulatoryNotice.draft(
            id=PharmacistRegulatoryNoticeId("notice-002"),
            staff_id=StaffId("staff-link-1"),
            store_id=StoreId("store-1"),
            movement_kind=PharmacistMovementKind.HIRE,
            recipient_kind=PharmacistNoticeRecipientKind.PUBLIC_ASSISTANCE,
            recipient="福祉事務所",
            effective_date=date(2026, 4, 1),
            submission_deadline=date(2026, 3, 31),
            created_at=_at("2026-04-01T00:00:00+00:00"),
        )

    submitted = _draft().submit(submitted_at=_at("2026-04-10T00:00:00+00:00"))
    with pytest.raises(InvalidPharmacistRegulatoryNoticeError):
        submitted.submit(submitted_at=_at("2026-04-11T00:00:00+00:00"))
    with pytest.raises(InvalidPharmacistRegulatoryNoticeError):
        submitted.accept(accepted_at=_at("2026-04-01T00:00:00+00:00"))
    accepted = submitted.accept(accepted_at=_at("2026-04-12T00:00:00+00:00"))
    with pytest.raises(InvalidPharmacistRegulatoryNoticeError):
        accepted.return_for_correction(
            returned_at=_at("2026-04-13T00:00:00+00:00"), return_reason="事後の差戻し"
        )
