"""同一グループ判定（GroupAssessment）の識別子・プリミティブのドメイン単体テスト。"""

from dataclasses import FrozenInstanceError

import pytest

from app.domain.facility_compliance import (
    FacilityComplianceError,
    GroupAssessmentId,
    GroupAssessmentNotFoundError,
    InvalidGroupAssessmentError,
    ReimbursementRegimeVersion,
)
from app.domain.foundation.exceptions import (
    DomainNotFoundError,
    DomainValidationError,
)


def test_group_assessment_id_parse_strips_whitespace() -> None:
    assessment_id = GroupAssessmentId.parse("  ga-001 ")
    assert assessment_id.value == "ga-001"


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "a" * 129,
        "bad id",
        "判定-ID",
    ],
)
def test_group_assessment_id_rejects_invalid_formats(raw: str) -> None:
    with pytest.raises(DomainValidationError):
        GroupAssessmentId.parse(raw)


def test_group_assessment_id_is_immutable() -> None:
    assessment_id = GroupAssessmentId("ga-001")
    with pytest.raises(FrozenInstanceError):
        assessment_id.value = "ga-002"  # type: ignore[misc]


def test_reimbursement_regime_version_parse_strips_whitespace() -> None:
    version = ReimbursementRegimeVersion.parse("  2024-04 ")
    assert version.value == "2024-04"


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "a" * 65,
        "2024\n04",
    ],
)
def test_reimbursement_regime_version_rejects_invalid_formats(raw: str) -> None:
    with pytest.raises(DomainValidationError):
        ReimbursementRegimeVersion.parse(raw)


def test_group_assessment_not_found_error_carries_code_and_details() -> None:
    error = GroupAssessmentNotFoundError()
    assert error.code == "GROUP_ASSESSMENT_NOT_FOUND"
    assert error.details == {"resource": "group_assessment"}
    assert isinstance(error, FacilityComplianceError)
    assert isinstance(error, DomainNotFoundError)


def test_invalid_group_assessment_error_is_validation_error() -> None:
    error = InvalidGroupAssessmentError()
    assert error.code == "INVALID_GROUP_ASSESSMENT"
    assert isinstance(error, FacilityComplianceError)
    assert isinstance(error, DomainValidationError)
