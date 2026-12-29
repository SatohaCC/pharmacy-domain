"""かかりつけ薬剤師要件評価の境界値と確定条件。"""

from datetime import date
from decimal import Decimal

import pytest

from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.staff.entities import FamilyPharmacistAssessment
from app.domain.staff.identifiers import FamilyPharmacistAssessmentId
from app.domain.staff.services import evaluate_family_pharmacist_requirements
from app.domain.staff.value_objects import FamilyPharmacistRequirementInput

_AS_OF = date(2026, 4, 1)
# 基準日の6か月前ちょうど（店舗在籍6か月以上の境界値）。
_STORE_TENURE_START_AT_THRESHOLD = date(2025, 10, 1)
# 基準日の6か月前より1日遅い開始日（店舗在籍が境界値に1日不足）。
_STORE_TENURE_START_ONE_DAY_LATE = date(2025, 10, 2)
# 経験3年から1日分（1年を365日として1日＝1/365年）を引いた値。
_EXPERIENCE_ONE_DAY_SHORT_OF_THREE_YEARS = Decimal(3) - Decimal(1) / Decimal(365)


def _requirement_input(**overrides: object) -> FamilyPharmacistRequirementInput:
    """全要件を満たす入力を生成し、指定項目だけを差し替える。"""
    values: dict[str, object] = {
        "weekly_hours": Decimal(31),
        "as_of": _AS_OF,
        "store_tenure_start": _STORE_TENURE_START_AT_THRESHOLD,
        "experience_years": Decimal(3),
        "certified_pharmacist_verified": True,
        "community_activity_verified": True,
        "full_time_average_tenure_years": Decimal(1),
        "managing_pharmacist_tenure_years": Decimal(0),
        "unverified_evidence_ids": (),
    }
    values.update(overrides)
    return FamilyPharmacistRequirementInput(**values)  # type: ignore[arg-type]


def _assessment(
    requirement_input: FamilyPharmacistRequirementInput,
) -> FamilyPharmacistAssessment:
    """識別子付きの評価を生成する。"""
    return FamilyPharmacistAssessment.assess(
        id=FamilyPharmacistAssessmentId.parse("family-pharmacist-assessment-1"),
        requirement_input=requirement_input,
    )


def test_weekly_hours_threshold_is_inclusive() -> None:
    # Arrange / Act / Assert: 週31時間ちょうどは充足し、30.99時間は不足する。
    person_missing, _store_missing = evaluate_family_pharmacist_requirements(
        _requirement_input(weekly_hours=Decimal(31))
    )
    assert person_missing == ()

    person_missing, _store_missing = evaluate_family_pharmacist_requirements(
        _requirement_input(weekly_hours=Decimal("30.99"))
    )
    assert person_missing == ("weekly_hours",)


def test_store_tenure_six_months_boundary_is_inclusive_within_one_day() -> None:
    # Arrange / Act / Assert: 基準日の6か月前ちょうどは充足し、1日遅い開始日は不足する。
    person_missing, _store_missing = evaluate_family_pharmacist_requirements(
        _requirement_input(store_tenure_start=_STORE_TENURE_START_AT_THRESHOLD)
    )
    assert person_missing == ()

    person_missing, _store_missing = evaluate_family_pharmacist_requirements(
        _requirement_input(store_tenure_start=_STORE_TENURE_START_ONE_DAY_LATE)
    )
    assert person_missing == ("store_tenure",)


def test_pharmacy_experience_three_years_boundary_is_inclusive_within_one_day() -> None:
    # Arrange / Act / Assert: 経験3年ちょうどは充足し、1日分を引いた値は不足する。
    person_missing, _store_missing = evaluate_family_pharmacist_requirements(
        _requirement_input(experience_years=Decimal(3))
    )
    assert person_missing == ()

    person_missing, _store_missing = evaluate_family_pharmacist_requirements(
        _requirement_input(experience_years=_EXPERIENCE_ONE_DAY_SHORT_OF_THREE_YEARS)
    )
    assert person_missing == ("pharmacy_experience",)


@pytest.mark.parametrize(
    ("full_time_average_tenure_years", "managing_pharmacist_tenure_years", "expected"),
    [
        (Decimal(1), Decimal(3), ()),
        (Decimal(1), Decimal(0), ()),
        (Decimal(0), Decimal(3), ()),
        (
            Decimal("0.999"),
            Decimal("2.999"),
            ("full_time_average_tenure", "managing_pharmacist_tenure"),
        ),
    ],
)
def test_store_requirement_is_an_or_of_the_two_tenures(
    full_time_average_tenure_years: Decimal,
    managing_pharmacist_tenure_years: Decimal,
    expected: tuple[str, ...],
) -> None:
    # Arrange / Act / Assert: 常勤平均1年以上または管理薬剤師3年以上の真理値表どおりに評価する。
    _person_missing, store_missing = evaluate_family_pharmacist_requirements(
        _requirement_input(
            full_time_average_tenure_years=full_time_average_tenure_years,
            managing_pharmacist_tenure_years=managing_pharmacist_tenure_years,
        )
    )

    assert store_missing == expected


def test_unverified_evidence_is_separated_from_missing_requirements() -> None:
    # Arrange: 本人要件は満たし、店舗要件が不足し、未確認根拠が1件ある。
    assessment = _assessment(
        _requirement_input(
            full_time_average_tenure_years=Decimal(0),
            managing_pharmacist_tenure_years=Decimal(0),
            unverified_evidence_ids=("evidence-unverified-1",),
        )
    )

    # Act / Assert: 本人・店舗・未確認根拠は別々に保持され、確定は拒否される。
    assert assessment.person_missing == ()
    assert assessment.store_missing == ("full_time_average_tenure", "managing_pharmacist_tenure")
    assert assessment.unverified_evidence_ids == ("evidence-unverified-1",)
    with pytest.raises(DomainValidationError):
        assessment.finalize()


def test_unverified_evidence_alone_rejects_finalize() -> None:
    # Arrange: 要件はすべて満たすが未確認根拠が残る。
    assessment = _assessment(_requirement_input(unverified_evidence_ids=("evidence-unverified-1",)))

    # Act / Assert: 不足がなくても未確認根拠があれば確定できない。
    assert assessment.person_missing == ()
    assert assessment.store_missing == ()
    with pytest.raises(DomainValidationError):
        assessment.finalize()


def test_finalize_succeeds_when_every_requirement_is_met() -> None:
    # Arrange: 全要件を満たす評価。
    assessment = _assessment(_requirement_input())

    # Act
    finalized = assessment.finalize()

    # Assert: 確定済みとなり、元の評価は変更されない。
    assert finalized.finalized is True
    assert finalized.person_missing == ()
    assert finalized.store_missing == ()
    assert finalized.unverified_evidence_ids == ()
    assert assessment.finalized is False


def test_finalize_rejects_missing_person_requirement() -> None:
    # Arrange: 確認済み認定薬剤師がないため本人要件が不足する。
    assessment = _assessment(_requirement_input(certified_pharmacist_verified=False))

    # Act / Assert
    assert assessment.person_missing == ("certified_pharmacist",)
    with pytest.raises(DomainValidationError):
        assessment.finalize()


def test_finalize_rejects_already_finalized_assessment() -> None:
    # Arrange: すでに確定済みの評価。
    finalized = _assessment(_requirement_input()).finalize()

    # Act / Assert: 再確定は拒否される。
    with pytest.raises(DomainConflictError):
        finalized.finalize()
