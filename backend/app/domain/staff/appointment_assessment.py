"""届出対象となる管理薬剤師の就任要件。"""

from datetime import date
from decimal import Decimal
from typing import Literal

type MissingManagingPharmacistRequirement = Literal[
    "appointment", "pharmacy_experience", "weekly_hours", "continuous_tenure"
]


def _one_year_before(day: date) -> date | None:
    if day.year == 1:
        return None
    if day.month == 2 and day.day == 29:
        return date(day.year - 1, 2, 28)
    return day.replace(year=day.year - 1)


def missing_managing_pharmacist_requirements(
    as_of: date,
    experience_years: Decimal | None,
    weekly_hours: Decimal,
    tenure_start: date,
) -> tuple[MissingManagingPharmacistRequirement, ...]:
    """基準日の経験年数・週勤務時間・継続在籍の不足項目を返す。"""
    missing: list[MissingManagingPharmacistRequirement] = []
    if experience_years is None or experience_years < Decimal(5):
        missing.append("pharmacy_experience")
    if weekly_hours < Decimal(32):
        missing.append("weekly_hours")
    one_year_before = _one_year_before(as_of)
    if one_year_before is None or tenure_start > one_year_before:
        missing.append("continuous_tenure")
    return tuple(missing)
