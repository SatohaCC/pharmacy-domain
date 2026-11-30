"""管理薬剤師要件の境界値。"""

from datetime import date
from decimal import Decimal

from app.domain.staff.appointment_assessment import missing_managing_pharmacist_requirements


def test_every_managing_pharmacist_threshold_is_inclusive() -> None:
    assert (
        missing_managing_pharmacist_requirements(
            date(2025, 4, 1), Decimal("5"), Decimal("32"), date(2024, 4, 1)
        )
        == ()
    )
    assert missing_managing_pharmacist_requirements(
        date(2025, 4, 1), Decimal("4.999"), Decimal("31.999"), date(2024, 4, 2)
    ) == ("pharmacy_experience", "weekly_hours", "continuous_tenure")


def test_leap_day_comparison_uses_one_calendar_year_before_as_of() -> None:
    assert missing_managing_pharmacist_requirements(
        date(2025, 2, 28), Decimal("5"), Decimal("32"), date(2024, 2, 29)
    ) == ("continuous_tenure",)
    assert (
        missing_managing_pharmacist_requirements(
            date(2025, 3, 1), Decimal("5"), Decimal("32"), date(2024, 2, 29)
        )
        == ()
    )
