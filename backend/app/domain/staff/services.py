"""スタッフの判定・計算ドメインサービス。"""

from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal

from app.domain.staff.entities import WorkRecord
from app.domain.staff.value_objects import (
    MissingManagingPharmacistRequirement,
    WorkSpan,
)


def _overlap_microseconds(left: WorkSpan, right: WorkSpan) -> int:
    """2区間の重なりをマイクロ秒で返す（`work_fte.py` から逐語移設）。"""
    overlap = min(left.end, right.end) - max(left.start, right.start)
    return max(0, overlap // timedelta(microseconds=1))


def net_work_microseconds(work: WorkRecord, period: WorkSpan) -> int:
    """期間と重なる時間から、期間内の休憩時間を引く。"""
    return _overlap_microseconds(work.span, period) - sum(
        _overlap_microseconds(rest, period) for rest in work.breaks
    )


MANAGING_PHARMACIST_WARNING_MESSAGES: dict[str, str] = {
    "pharmacy_experience": "保険薬剤師としての薬局勤務経験5年以上の要件を満たしていません。",
    "weekly_hours": "週32時間以上勤務の要件を満たしていません。",
    "continuous_tenure": "当該店舗での1年以上継続在籍の要件を満たしていません。",
}


def format_managing_pharmacist_warnings(missing: Sequence[str]) -> tuple[str, ...]:
    """不足項目コード一覧を日本語の警告メッセージ一覧へ変換する。"""
    return tuple(
        MANAGING_PHARMACIST_WARNING_MESSAGES[code]
        for code in missing
        if code in MANAGING_PHARMACIST_WARNING_MESSAGES
    )


def _one_year_before(day: date) -> date | None:
    """1年前の同日を返す。存在しない日は切上げ・年始は None。"""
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
