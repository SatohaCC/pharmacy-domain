"""実績の勤務時間と制度版に基づく常勤換算。"""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction
from typing import Literal

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.staff.attendance import WorkRecord, WorkSpan

type FteRoundingMode = Literal["down", "half_up", "up"]

_MICROSECONDS_PER_HOUR = 3_600_000_000


def _overlap_microseconds(left: WorkSpan, right: WorkSpan) -> int:
    overlap = min(left.end, right.end) - max(left.start, right.start)
    return max(0, overlap // timedelta(microseconds=1))


def net_work_microseconds(work: WorkRecord, period: WorkSpan) -> int:
    """期間と重なる時間から、期間内の休憩時間を引く。"""
    return _overlap_microseconds(work.span, period) - sum(
        _overlap_microseconds(rest, period) for rest in work.breaks
    )


@dataclass(frozen=True, slots=True)
class FteRule:
    """対象期間全体の分母と丸め規則。"""

    denominator_hours: Decimal
    decimal_places: int
    rounding: FteRoundingMode

    def __post_init__(self) -> None:
        if not self.denominator_hours.is_finite() or self.denominator_hours <= 0:
            raise DomainValidationError("分母には正の時間数を指定してください。")
        if not 0 <= self.decimal_places <= 6 or self.rounding not in ("down", "half_up", "up"):
            raise DomainValidationError("丸め桁数または丸め規則が不正です。")

    def calculate(self, microseconds: int) -> Decimal:
        """勤務時間を分母で割り、指定桁で一度だけ丸める。"""
        scaled = Fraction(
            microseconds * 10**self.decimal_places, _MICROSECONDS_PER_HOUR
        ) / Fraction(self.denominator_hours)
        units, remainder = divmod(scaled.numerator, scaled.denominator)
        if (self.rounding == "up" and remainder > 0) or (
            self.rounding == "half_up" and 2 * remainder >= scaled.denominator
        ):
            units += 1
        return Decimal(f"{units}e-{self.decimal_places}")
