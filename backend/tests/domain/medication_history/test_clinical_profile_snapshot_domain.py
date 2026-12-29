"""確定時点の頭書きと確定済み記録の不変性を検証する。"""

from dataclasses import FrozenInstanceError, replace

import pytest

from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.medication_history.primitives import NsipsReceiptVersion
from app.domain.medication_history.value_objects import (
    ClinicalProfile,
    ClinicalProfileSnapshot,
    MedicationEntry,
    NsipsDifferenceConfirmation,
)
from tests.domain.medication_history.test_revisions import _AUTHOR, _confirmed_event, _now


def test_snapshot_captures_clinical_fields_as_immutable_values() -> None:
    profile = ClinicalProfile(
        ("花粉",),
        ("眠気",),
        concomitant_medications=(MedicationEntry(brand_name="併用薬"),),
        has_ongoing_precaution=True,
    )
    snapshot = ClinicalProfileSnapshot.from_profile(profile, captured_at=_now())
    assert snapshot.allergies == profile.allergies
    assert snapshot.adverse_reactions == profile.adverse_reactions
    assert snapshot.concomitant_medications == profile.concomitant_medications
    assert snapshot.has_ongoing_precaution
    assert snapshot.captured_at == _now()
    with pytest.raises(FrozenInstanceError):
        snapshot.allergies = ("別の薬",)  # type: ignore[misc]  # 実行時の不変性を検証する。


def test_confirm_captures_snapshot_once() -> None:
    pending = replace(_confirmed_event(), confirmed_at=None, confirmed_by=None)
    profile = ClinicalProfile(("花粉",), ())
    snapshot = ClinicalProfileSnapshot.from_profile(profile, captured_at=_now())
    confirmed = pending.confirm(
        _AUTHOR, _now(), pending.version, True, clinical_profile_snapshot=snapshot
    )
    assert confirmed.clinical_profile_snapshot == snapshot
    assert pending.clinical_profile_snapshot is None
    other = ClinicalProfileSnapshot.from_profile(replace(profile, allergies=()), captured_at=_now())
    with pytest.raises(DomainConflictError):
        confirmed.confirm(_AUTHOR, _now(), confirmed.version, True, clinical_profile_snapshot=other)
    assert confirmed.clinical_profile_snapshot == snapshot


def test_unconfirmed_event_rejects_clinical_profile_snapshot() -> None:
    snapshot = ClinicalProfileSnapshot.from_profile(
        ClinicalProfile(("花粉",), ()), captured_at=_now()
    )
    with pytest.raises(DomainValidationError):
        replace(
            _confirmed_event(),
            confirmed_at=None,
            confirmed_by=None,
            clinical_profile_snapshot=snapshot,
        )


def test_nsips_change_and_recomplete_preserve_clinical_profile_snapshot() -> None:
    pending = replace(_confirmed_event(), confirmed_at=None, confirmed_by=None)
    snapshot = ClinicalProfileSnapshot.from_profile(
        ClinicalProfile(("花粉",), ("眠気",), has_ongoing_precaution=True), captured_at=_now()
    )
    confirmed = pending.confirm(
        _AUTHOR, _now(), pending.version, True, clinical_profile_snapshot=snapshot
    )
    reopened = confirmed.apply_nsips_change(1, confirmed.version)
    assert reopened.reopen_pending is True
    assert reopened.clinical_profile_snapshot == snapshot

    confirmation = NsipsDifferenceConfirmation(
        event_id=reopened.id,
        tenant_id=reopened.tenant_id,
        store_id=reopened.store_id,
        receipt_version=NsipsReceiptVersion(1),
        confirmed_by=_AUTHOR,
        confirmed_at=_now(),
        base_event_version=reopened.version,
    )
    recompleted = reopened.reconfirm_nsips_difference(confirmation, reopened.version)
    assert recompleted.reopen_pending is False
    assert recompleted.clinical_profile_snapshot == snapshot
