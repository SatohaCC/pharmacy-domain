"""患者区分と患者頭書きの有効期間を検証する。"""

from datetime import date

import pytest

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.medication_history import value_objects


def test_care_status_filter_values() -> None:
    status_type = getattr(value_objects, "CareStatusFilter", ())
    assert [item.value for item in status_type] == [
        "unconfirmed_today",
        "ongoing_precaution",
        "follow_up_today",
        "primary_pharmacist_consent",
        "specific_management_target",
    ]


def test_clinical_profile_rejects_reversed_periods_but_accepts_equal_dates() -> None:
    today = date(2027, 1, 15)
    later = date(2027, 1, 16)
    assert hasattr(value_objects.ClinicalProfile, "primary_pharmacist_consent_from")
    profile = value_objects.ClinicalProfile(
        allergies=(),
        adverse_reactions=(),
        primary_pharmacist_consent_from=today,
        primary_pharmacist_consent_to=today,
        specific_management_valid_from=today,
        specific_management_valid_to=today,
    )
    assert profile.primary_pharmacist_consent_to == profile.specific_management_valid_to == today

    with pytest.raises(DomainValidationError):
        value_objects.ClinicalProfile(
            allergies=(),
            adverse_reactions=(),
            primary_pharmacist_consent_from=later,
            primary_pharmacist_consent_to=today,
        )
    with pytest.raises(DomainValidationError):
        value_objects.ClinicalProfile(
            allergies=(),
            adverse_reactions=(),
            specific_management_valid_from=later,
            specific_management_valid_to=today,
        )
