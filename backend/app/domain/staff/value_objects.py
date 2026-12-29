"""スタッフの値オブジェクト。"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Literal

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId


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


# 以下は `leave.py` からの逐語移設である。
class LeaveCategory(StrEnum):
    """休業の区分（産前産後・育児・介護）。"""

    MATERNITY = "maternity"
    CHILDCARE = "childcare"
    CAREGIVING = "caregiving"


@dataclass(frozen=True, slots=True)
class CombinedStoreTenure:
    """店舗別の合算在籍期間と算定根拠。

    休業前日数と復職後日数は呼び出し側（配属履歴の集計）が確定させ、
    休業記録側は合算可否と根拠文の組み立てを受け持つ。
    """

    store_id: StoreId
    pre_leave_days: int
    post_return_days: int
    combined_days: int
    carried_over: bool
    basis: str


# 以下は `family_pharmacist_assessment.py` からの逐語移設である。
type MissingFamilyPharmacistPersonRequirement = Literal[
    "weekly_hours",
    "store_tenure",
    "pharmacy_experience",
    "certified_pharmacist",
    "community_activity",
]

type MissingFamilyPharmacistStoreRequirement = Literal[
    "full_time_average_tenure",
    "managing_pharmacist_tenure",
]


@dataclass(frozen=True, slots=True)
class FamilyPharmacistRequirementInput:
    """かかりつけ薬剤師要件の評価に必要な確認済みの入力値。

    呼び出し側は休業前後の合算を反映した実効在籍開始日（#475 の合算日数から換算）と、
    確認済み（``VERIFIED``）の自己研鑽実績だけを充足判定に使うこと。
    未確認・差戻しの根拠は判定に使わず ``unverified_evidence_ids`` へ分離する。
    """

    weekly_hours: Decimal
    as_of: date
    store_tenure_start: date
    experience_years: Decimal
    certified_pharmacist_verified: bool
    community_activity_verified: bool
    full_time_average_tenure_years: Decimal
    managing_pharmacist_tenure_years: Decimal
    unverified_evidence_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for field_name, value in (
            ("weekly_hours", self.weekly_hours),
            ("experience_years", self.experience_years),
            ("full_time_average_tenure_years", self.full_time_average_tenure_years),
            ("managing_pharmacist_tenure_years", self.managing_pharmacist_tenure_years),
        ):
            if not value.is_finite() or value < 0:
                raise DomainValidationError(
                    "要件評価の数値は0以上の有限値を指定してください。",
                    details={"field": field_name},
                )
        if any(not evidence_id.strip() for evidence_id in self.unverified_evidence_ids):
            raise DomainValidationError(
                "未確認根拠の識別子を確認してください。",
                details={"field": "unverified_evidence_ids"},
            )
        object.__setattr__(
            self,
            "unverified_evidence_ids",
            tuple(dict.fromkeys(self.unverified_evidence_ids)),
        )


# 以下は `professional_development.py` からの逐語移設である。
class DevelopmentCategory(StrEnum):
    """研修・地域活動・認定資格更新の区分。"""

    CERTIFICATION_RENEWAL = "certification_renewal"
    TRAINING = "training"
    COMMUNITY_ACTIVITY = "community_activity"


class VerificationStatus(StrEnum):
    """実績・資格更新の根拠確認状態。"""

    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    REJECTED = "rejected"


# 以下は `regulatory_notices.py` からの逐語移設である。
class PharmacistMovementKind(StrEnum):
    """薬剤師の異動の種別。"""

    HIRE = "hire"
    RESIGNATION = "resignation"
    TRANSFER = "transfer"
    MANAGING_PHARMACIST_CHANGE = "managing_pharmacist_change"


class PharmacistNoticeRecipientKind(StrEnum):
    """届出の提出先の種別。"""

    REGIONAL_BUREAU = "regional_bureau"
    HEALTH_CENTER = "health_center"
    PUBLIC_ASSISTANCE = "public_assistance"
    INDEPENDENCE_SUPPORT = "independence_support"
    OTHER = "other"


class PharmacistNoticeStatus(StrEnum):
    """届出の状態。preparing → submitted → accepted が基本遷移である。"""

    PREPARING = "preparing"
    SUBMITTED = "submitted"
    ACCEPTED = "accepted"
    RETURNED = "returned"
