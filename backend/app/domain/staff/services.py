"""スタッフの判定・計算ドメインサービス。"""

import calendar
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.staff.entities import StaffLeaveRecord, WorkRecord
from app.domain.staff.value_objects import (
    CombinedStoreTenure,
    FamilyPharmacistRequirementInput,
    MissingFamilyPharmacistPersonRequirement,
    MissingFamilyPharmacistStoreRequirement,
    MissingManagingPharmacistRequirement,
    WorkSpan,
)
from app.domain.store.identifiers import StoreId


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


# 以下は `leave.py` からの逐語移設である。
def _require_tenure_days(value: int, *, field: str) -> None:
    """在籍日数が0以上の整数であることを検証する。"""
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise DomainValidationError(
            "在籍期間の日数は0以上の整数で指定してください。",
            details={"field": field},
        )


def _tenure_basis_text(
    *,
    carried_over: bool,
    returned: bool,
    pre_leave_days: int,
    post_return_days: int,
    combined_days: int,
) -> str:
    """合算可否に応じた算定根拠文を組み立てる。"""
    if not returned:
        return (
            "復職が未登録のため合算を確定しない。"
            f"休業前{pre_leave_days}日と復職後{post_return_days}日は合算しない。"
        )
    if carried_over:
        return (
            "同一店舗へ復職したため休業前後の在籍期間を合算する。"
            f"休業前{pre_leave_days}日と復職後{post_return_days}日を合算し{combined_days}日とする。"
        )
    return (
        "別店舗への復職または対象外店舗のため合算しない。"
        f"休業前{pre_leave_days}日は含めず復職後{post_return_days}日を{combined_days}日とする。"
    )


def assess_store_tenure(
    records: tuple[StaffLeaveRecord, ...],
    store_id: StoreId,
    pre_leave_days: int,
    post_return_days: int,
) -> CombinedStoreTenure:
    """指定店舗の合算在籍期間を休業記録群から算定する。

    後続の要件評価（かかりつけ薬剤師等）が参照する店舗別の合算根拠を返す。
    同一店舗復職の記録が一つでもあれば休業前後を合算し、
    なければ復職後のみを在籍期間とする。
    """
    _require_tenure_days(pre_leave_days, field="pre_leave_days")
    _require_tenure_days(post_return_days, field="post_return_days")
    carried = any(record.carries_over_tenure_to(store_id) for record in records)
    returned = any(record.return_date is not None for record in records)
    combined = pre_leave_days + post_return_days if carried else post_return_days
    return CombinedStoreTenure(
        store_id=store_id,
        pre_leave_days=pre_leave_days,
        post_return_days=post_return_days,
        combined_days=combined,
        carried_over=carried,
        basis=_tenure_basis_text(
            carried_over=carried,
            returned=returned,
            pre_leave_days=pre_leave_days,
            post_return_days=post_return_days,
            combined_days=combined,
        ),
    )


# 以下は `family_pharmacist_assessment.py` からの逐語移設である。
_WEEKLY_HOURS_THRESHOLD = Decimal(31)
_EXPERIENCE_YEARS_THRESHOLD = Decimal(3)
_FULL_TIME_AVERAGE_TENURE_YEARS_THRESHOLD = Decimal(1)
_MANAGING_PHARMACIST_TENURE_YEARS_THRESHOLD = Decimal(3)


def _months_before(day: date, months: int) -> date:
    """指定した月数だけ前倒しした日付を返す。"""
    month_index = day.year * 12 + (day.month - 1) - months
    year, month_zero_based = divmod(month_index, 12)
    month = month_zero_based + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def evaluate_family_pharmacist_requirements(
    requirement_input: FamilyPharmacistRequirementInput,
) -> tuple[
    tuple[MissingFamilyPharmacistPersonRequirement, ...],
    tuple[MissingFamilyPharmacistStoreRequirement, ...],
]:
    """本人要件と店舗要件の不足項目を分けて返す純粋な評価関数。"""
    person_missing: list[MissingFamilyPharmacistPersonRequirement] = []
    if requirement_input.weekly_hours < _WEEKLY_HOURS_THRESHOLD:
        person_missing.append("weekly_hours")
    if requirement_input.store_tenure_start > _months_before(requirement_input.as_of, 6):
        person_missing.append("store_tenure")
    if requirement_input.experience_years < _EXPERIENCE_YEARS_THRESHOLD:
        person_missing.append("pharmacy_experience")
    if not requirement_input.certified_pharmacist_verified:
        person_missing.append("certified_pharmacist")
    if not requirement_input.community_activity_verified:
        person_missing.append("community_activity")

    store_missing: list[MissingFamilyPharmacistStoreRequirement] = []
    if (
        requirement_input.full_time_average_tenure_years < _FULL_TIME_AVERAGE_TENURE_YEARS_THRESHOLD
        and requirement_input.managing_pharmacist_tenure_years
        < _MANAGING_PHARMACIST_TENURE_YEARS_THRESHOLD
    ):
        store_missing.extend(["full_time_average_tenure", "managing_pharmacist_tenure"])

    return tuple(person_missing), tuple(store_missing)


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
