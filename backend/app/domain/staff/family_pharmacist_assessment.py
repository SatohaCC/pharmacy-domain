"""かかりつけ薬剤師の要件評価。"""

import calendar
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Literal, Self

from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.staff.identifiers import FamilyPharmacistAssessmentId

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

_WEEKLY_HOURS_THRESHOLD = Decimal(31)
_EXPERIENCE_YEARS_THRESHOLD = Decimal(3)
_FULL_TIME_AVERAGE_TENURE_YEARS_THRESHOLD = Decimal(1)
_MANAGING_PHARMACIST_TENURE_YEARS_THRESHOLD = Decimal(3)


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


@dataclass(frozen=True, slots=True)
class FamilyPharmacistAssessment:
    """本人・店舗の不足と未確認根拠を分離して保持する要件評価。"""

    id: FamilyPharmacistAssessmentId
    person_missing: tuple[MissingFamilyPharmacistPersonRequirement, ...]
    store_missing: tuple[MissingFamilyPharmacistStoreRequirement, ...]
    unverified_evidence_ids: tuple[str, ...]
    finalized: bool = False

    def __post_init__(self) -> None:
        if self.finalized and (
            self.person_missing or self.store_missing or self.unverified_evidence_ids
        ):
            raise DomainValidationError(
                "不足項目または未確認根拠がある評価は確定できません。",
                details={"assessment_id": self.id.value},
            )

    @classmethod
    def assess(
        cls,
        *,
        id: FamilyPharmacistAssessmentId,
        requirement_input: FamilyPharmacistRequirementInput,
    ) -> Self:
        """確認済み入力から本人・店舗・未確認根拠を分けた評価を生成する。"""
        person_missing, store_missing = evaluate_family_pharmacist_requirements(requirement_input)
        return cls(
            id=id,
            person_missing=person_missing,
            store_missing=store_missing,
            unverified_evidence_ids=requirement_input.unverified_evidence_ids,
        )

    def finalize(self) -> Self:
        """不足と未確認根拠がなければ確定する。"""
        if self.finalized:
            raise DomainConflictError(
                "確定済みの評価は再確定できません。",
                details={"assessment_id": self.id.value},
            )
        if self.person_missing or self.store_missing or self.unverified_evidence_ids:
            raise DomainValidationError(
                "不足項目または未確認根拠があるため確定できません。",
                details={"assessment_id": self.id.value},
            )
        return replace(self, finalized=True)
