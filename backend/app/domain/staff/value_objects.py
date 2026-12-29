"""スタッフの値オブジェクト。"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Literal

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime


class DeclarationState(StrEnum):
    """他法人での兼務に関する申告・確認の状態（`appointments.py` から逐語移設）。"""

    UNREPORTED = "unreported"
    DECLARED = "declared"
    CONFIRMED = "confirmed"


class WorkKind(StrEnum):
    """予定と実績を区別する（`attendance.py` から逐語移設）。"""

    PLANNED = "planned"
    ACTUAL = "actual"


@dataclass(frozen=True, slots=True)
class WorkSpan:
    """勤務または休憩を半開時間区間で表す（`attendance.py` から逐語移設）。"""

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        try:
            start = AwareDatetime(self.start).value.astimezone(UTC)
            end = AwareDatetime(self.end).value.astimezone(UTC)
        except OverflowError as exc:
            raise DomainValidationError("UTC で表現できる日時を指定してください。") from exc
        if start >= end:
            raise DomainValidationError("終了日時は開始日時より後である必要があります。")
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)

    def overlaps(self, other: WorkSpan) -> bool:
        """区間に共通する時間があるかを判定する。"""
        return self.start < other.end and other.start < self.end


type FteRoundingMode = Literal["down", "half_up", "up"]

_MICROSECONDS_PER_HOUR = 3_600_000_000


@dataclass(frozen=True, slots=True)
class FteRule:
    """対象期間全体の分母と丸め規則（`work_fte.py` から逐語移設）。"""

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


class StatutoryPostScope(StrEnum):
    """法定・責任者ポストの任命スコープ（`statutory_posts.py` から逐語移設）。"""

    CORPORATION = "corporation"
    STORE = "store"


class StatutoryPostType(StrEnum):
    """法定・責任者ポスト種別。将来の店舗/法人ポスト追加に対応。"""

    SECURITY_OFFICER = "security_officer"

    def allowed_scope(self) -> StatutoryPostScope:
        """このポストが許容する任命スコープを返す。"""
        if self == StatutoryPostType.SECURITY_OFFICER:
            return StatutoryPostScope.CORPORATION
        return StatutoryPostScope.STORE


type MissingManagingPharmacistRequirement = Literal[
    "appointment", "pharmacy_experience", "weekly_hours", "continuous_tenure"
]
