"""Issue #1058 TC06: CareEvent の NSIPS 変更方針（KEEP_COMPLETED / REOPEN）のドメイン検証。"""

from dataclasses import replace

import pytest

from app.domain.foundation.exceptions import DomainConflictError
from app.domain.medication_history.primitives import NsipsReceiptVersion
from app.domain.medication_history.value_objects import (
    MedicationEntry,
    NsipsChangePolicy,
    NsipsDifferenceConfirmation,
)
from tests.domain.medication_history.test_revisions import _AUTHOR, _confirmed_event, _now


def _drug(name: str, days: str = "30日") -> MedicationEntry:
    return MedicationEntry(
        brand_name=name,
        drug_code="1234567",
        dosage="朝食後",
        dose_per_time="1錠",
        frequency_per_day="1回",
        days=days,
        dispensed_quantity="30",
    )


def test_csv_overwrite_keep_completed_keeps_confirmed_and_marks_change_visible() -> None:
    """KEEP_COMPLETED 方針では CSV 上書き後も完了を維持し、変更表示フラグのみ立てる。"""
    base = _confirmed_event()
    keep_settings = replace(base.settings, nsips_change_policy=NsipsChangePolicy.KEEP_COMPLETED)
    confirmed = replace(base, settings=keep_settings, nsips_receipt_version=1)
    updated_drugs = (_drug("アムロジピン錠5mg", "14日"),)

    updated = confirmed.apply_csv_overwrite(
        occurred_at=_now(),
        dispensed_medications=updated_drugs,
        source_content_hash="hash-v2",
        nsips_receipt_version=2,
    )

    assert updated.dispensed_medications == updated_drugs
    assert updated.source_content_hash == "hash-v2"
    assert updated.nsips_receipt_version == 2
    assert updated.version == confirmed.version + 1
    assert updated.draft == confirmed.draft
    assert updated.confirmed_by == confirmed.confirmed_by
    assert updated.confirmed_at == confirmed.confirmed_at
    assert updated.reopen_pending is False
    assert updated.nsips_change_visible is True


def test_csv_overwrite_reopen_marks_pending_and_recomplete_requires_latest_version() -> None:
    """REOPEN 方針では CSV 上書きで再完了待ちになり、旧受信版の再完了は拒否される。"""
    base = _confirmed_event()
    reopen_settings = replace(base.settings, nsips_change_policy=NsipsChangePolicy.REOPEN)
    confirmed = replace(base, settings=reopen_settings, nsips_receipt_version=1)

    updated = confirmed.apply_csv_overwrite(
        occurred_at=_now(),
        dispensed_medications=(_drug("アムロジピン錠5mg", "14日"),),
        source_content_hash="hash-v2",
        nsips_receipt_version=2,
    )

    assert updated.reopen_pending is True
    assert updated.confirmed_at == confirmed.confirmed_at
    assert updated.confirmed_by == confirmed.confirmed_by
    assert updated.draft == confirmed.draft

    stale_confirmation = NsipsDifferenceConfirmation(
        event_id=updated.id,
        tenant_id=updated.tenant_id,
        store_id=updated.store_id,
        receipt_version=NsipsReceiptVersion(1),
        confirmed_by=_AUTHOR,
        confirmed_at=_now(),
        base_event_version=updated.version,
    )
    with pytest.raises(DomainConflictError):
        updated.reconfirm_nsips_difference(stale_confirmation, updated.version)

    latest_confirmation = replace(
        stale_confirmation,
        receipt_version=NsipsReceiptVersion(2),
    )
    recompleted = updated.reconfirm_nsips_difference(latest_confirmation, updated.version)
    assert recompleted.reopen_pending is False


def test_csv_overwrite_unconfirmed_event_does_not_mark_reopen_pending_or_visible() -> None:
    """未確定イベントへの CSV 上書きでは再完了待ち・変更表示フラグを立てない。"""
    base = _confirmed_event()
    keep_settings = replace(base.settings, nsips_change_policy=NsipsChangePolicy.KEEP_COMPLETED)
    unconfirmed = replace(
        base,
        settings=keep_settings,
        confirmed_at=None,
        confirmed_by=None,
        clinical_profile_snapshot=None,
        nsips_receipt_version=1,
    )

    updated = unconfirmed.apply_csv_overwrite(
        occurred_at=_now(),
        dispensed_medications=(_drug("アムロジピン錠5mg", "14日"),),
        source_content_hash="hash-v2",
        nsips_receipt_version=2,
    )

    assert updated.reopen_pending is False
    assert updated.nsips_change_visible is False
    assert updated.nsips_receipt_version == 2
    assert updated.version == unconfirmed.version + 1


def test_csv_overwrite_keep_completed_clears_existing_reopen_pending() -> None:
    """KEEP_COMPLETED 方針の実変更時に既存の再完了待ちを解消し確定情報と記載を保持する。"""
    base = _confirmed_event()
    keep_settings = replace(base.settings, nsips_change_policy=NsipsChangePolicy.KEEP_COMPLETED)
    pending = replace(
        base,
        settings=keep_settings,
        reopen_pending=True,
        nsips_receipt_version=1,
    )
    updated_drugs = (_drug("アムロジピン錠5mg", "14日"),)

    updated = pending.apply_csv_overwrite(
        occurred_at=_now(),
        dispensed_medications=updated_drugs,
        source_content_hash="hash-v2",
        nsips_receipt_version=2,
    )

    assert updated.reopen_pending is False
    assert updated.nsips_change_visible is True
    assert updated.draft == pending.draft
    assert updated.confirmed_by == pending.confirmed_by
    assert updated.confirmed_at == pending.confirmed_at
    assert updated.version == pending.version + 1
    assert updated.nsips_receipt_version == 2
