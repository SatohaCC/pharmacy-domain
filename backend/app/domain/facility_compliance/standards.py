"""施設基準の要件版・外部実績サマリー・適合性評価・行政届出と令和8年度改定の連動ルール。"""

from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Self

from app.domain.facility_compliance.exceptions import InvalidFacilityStandardError
from app.domain.facility_compliance.identifiers import (
    ComplianceAssessmentId,
    ExternalPerformanceSummaryId,
    FacilityStandardNotificationId,
    FacilityStandardRequirementVersionId,
    GroupAssessmentId,
)
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId

_MAX_CODE_LENGTH = 128
_MAX_TEXT_LENGTH = 512


def _require_non_blank(value: str, *, label: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise InvalidFacilityStandardError(
            f"{label}は空白を含まない文字列で指定してください。",
            details={"field": field_name},
        )
    if len(value) > _MAX_TEXT_LENGTH:
        raise InvalidFacilityStandardError(
            f"{label}は {_MAX_TEXT_LENGTH} 文字以内で指定してください。",
            details={"field": field_name},
        )
    return value


def _validate_period(start: date, end: date | None, *, label: str, field_name: str) -> None:
    if end is not None and end < start:
        raise InvalidFacilityStandardError(
            f"{label}の終了日は開始日以降を指定してください。",
            details={"field": field_name},
        )


@dataclass(frozen=True, slots=True)
class FacilityStandardRequirementVersion:
    """制度版・識別子・適用期間で固定する施設基準要件の版。"""

    id: FacilityStandardRequirementVersionId
    regime_version: ReimbursementRegimeVersion
    standard_code: str
    applicable_from: date
    applicable_to: date | None = None

    def __post_init__(self) -> None:
        _require_non_blank(self.standard_code, label="基準コード", field_name="standard_code")
        if len(self.standard_code) > _MAX_CODE_LENGTH:
            raise InvalidFacilityStandardError(
                f"基準コードは {_MAX_CODE_LENGTH} 文字以内で指定してください。",
                details={"field": "standard_code"},
            )
        _validate_period(
            self.applicable_from,
            self.applicable_to,
            label="要件の適用期間",
            field_name="applicable_to",
        )

    def is_applicable_on(self, basis_date: date) -> bool:
        """基準日が要件版の適用期間 [開始日, 終了日) に含まれるかを返す。"""
        return self.applicable_from <= basis_date and (
            self.applicable_to is None or basis_date < self.applicable_to
        )


@dataclass(frozen=True, slots=True)
class ExternalPerformanceSummary:
    """導入直後・譲受時等に手入力する外部集計値とその出典・確認時点の固定記録。"""

    id: ExternalPerformanceSummaryId
    store_id: StoreId
    target_period_start: date
    target_period_end: date
    source_note: str
    confirmed_at: AwareDatetime
    summary_values: tuple[tuple[str, Decimal], ...] = ()

    def __post_init__(self) -> None:
        _validate_period(
            self.target_period_start,
            self.target_period_end,
            label="外部実績の対象期間",
            field_name="target_period_end",
        )
        _require_non_blank(self.source_note, label="出典メモ", field_name="source_note")
        seen: set[str] = set()
        for key, value in self.summary_values:
            _require_non_blank(key, label="実績項目キー", field_name="summary_values")
            if key in seen:
                raise InvalidFacilityStandardError(
                    "実績項目キーは重複できません。",
                    details={"field": "summary_values"},
                )
            seen.add(key)
            if not value.is_finite():
                raise InvalidFacilityStandardError(
                    "実績サマリー値は有限の数値である必要があります。",
                    details={"field": "summary_values"},
                )

    def value_for(self, key: str) -> Decimal | None:
        """項目キーに対応する実績サマリー値を返す。存在しなければ None を返す。"""
        for item_key, value in self.summary_values:
            if item_key == key:
                return value
        return None


@dataclass(frozen=True, slots=True)
class EvidenceReferenceSnapshot:
    """評価・提出時点で固定する根拠データへの参照スナップショット。"""

    source_ref: str
    captured_at: AwareDatetime


class ComplianceResult(StrEnum):
    """要件×店舗×版ごとの適合性判定結果。"""

    SATISFIED = "satisfied"
    INSUFFICIENT = "insufficient"
    INDETERMINATE = "indeterminate"


def _validate_reasons(result: ComplianceResult, reasons: tuple[str, ...]) -> tuple[str, ...]:
    normalized = tuple(
        _require_non_blank(reason, label="判定理由", field_name="reasons") for reason in reasons
    )
    if result is ComplianceResult.SATISFIED and normalized:
        raise InvalidFacilityStandardError(
            "充足判定には不足・判定不能の理由を指定できません。",
            details={"field": "reasons"},
        )
    if result is not ComplianceResult.SATISFIED and not normalized:
        raise InvalidFacilityStandardError(
            "不足または判定不能の判定には理由を1件以上指定してください。",
            details={"field": "reasons"},
        )
    return normalized


@dataclass(frozen=True, slots=True)
class ComplianceAssessment:
    """要件×店舗×版ごとの適合性評価。根拠不足は indeterminate として明示する。

    根拠参照は #480 の同一グループ判定（``group_assessment_id`` が指す
    確定済み ``GroupAssessment``）と #476 の確認済み実績（``verified_evidence_ids``
    が指す ``VERIFIED`` の研修・地域活動実績のみ）を組み込む。未確認の実績は
    根拠に含めず、不足する場合は ``indeterminate`` として明示する。
    """

    id: ComplianceAssessmentId
    requirement_version_id: FacilityStandardRequirementVersionId
    store_id: StoreId
    result: ComplianceResult
    assessed_at: AwareDatetime
    assessed_by: str
    reasons: tuple[str, ...] = ()
    evidence_snapshots: tuple[EvidenceReferenceSnapshot, ...] = ()
    external_performance_summary_id: ExternalPerformanceSummaryId | None = None
    group_assessment_id: GroupAssessmentId | None = None
    verified_evidence_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_non_blank(self.assessed_by, label="判定者", field_name="assessed_by")
        object.__setattr__(self, "reasons", _validate_reasons(self.result, self.reasons))
        for evidence_id in self.verified_evidence_ids:
            _require_non_blank(
                evidence_id, label="確認済み実績ID", field_name="verified_evidence_ids"
            )
        if len(set(self.verified_evidence_ids)) != len(self.verified_evidence_ids):
            raise InvalidFacilityStandardError(
                "確認済み実績IDは重複できません。",
                details={"field": "verified_evidence_ids"},
            )

    def evidence_source_refs(self) -> tuple[str, ...]:
        """提出時に固定する根拠参照の一覧を返す。"""
        refs = [snapshot.source_ref for snapshot in self.evidence_snapshots]
        if self.group_assessment_id is not None:
            refs.append(f"group-assessment:{self.group_assessment_id.value}")
        refs.extend(f"verified-evidence:{item}" for item in self.verified_evidence_ids)
        if self.external_performance_summary_id is not None:
            refs.append(f"external-summary:{self.external_performance_summary_id.value}")
        return tuple(refs)

    @classmethod
    def satisfied(
        cls,
        *,
        id: ComplianceAssessmentId,
        requirement_version_id: FacilityStandardRequirementVersionId,
        store_id: StoreId,
        assessed_at: AwareDatetime,
        assessed_by: str,
        evidence_snapshots: tuple[EvidenceReferenceSnapshot, ...] = (),
        external_performance_summary_id: ExternalPerformanceSummaryId | None = None,
        group_assessment_id: GroupAssessmentId | None = None,
        verified_evidence_ids: tuple[str, ...] = (),
    ) -> Self:
        """要件を充足したと判定した評価を生成する。"""
        return cls(
            id=id,
            requirement_version_id=requirement_version_id,
            store_id=store_id,
            result=ComplianceResult.SATISFIED,
            assessed_at=assessed_at,
            assessed_by=assessed_by,
            evidence_snapshots=evidence_snapshots,
            external_performance_summary_id=external_performance_summary_id,
            group_assessment_id=group_assessment_id,
            verified_evidence_ids=verified_evidence_ids,
        )

    @classmethod
    def insufficient(
        cls,
        *,
        id: ComplianceAssessmentId,
        requirement_version_id: FacilityStandardRequirementVersionId,
        store_id: StoreId,
        assessed_at: AwareDatetime,
        assessed_by: str,
        reasons: tuple[str, ...],
        evidence_snapshots: tuple[EvidenceReferenceSnapshot, ...] = (),
        external_performance_summary_id: ExternalPerformanceSummaryId | None = None,
        group_assessment_id: GroupAssessmentId | None = None,
        verified_evidence_ids: tuple[str, ...] = (),
    ) -> Self:
        """要件を満たさないと判定した評価を生成する。"""
        return cls(
            id=id,
            requirement_version_id=requirement_version_id,
            store_id=store_id,
            result=ComplianceResult.INSUFFICIENT,
            assessed_at=assessed_at,
            assessed_by=assessed_by,
            reasons=reasons,
            evidence_snapshots=evidence_snapshots,
            external_performance_summary_id=external_performance_summary_id,
            group_assessment_id=group_assessment_id,
            verified_evidence_ids=verified_evidence_ids,
        )

    @classmethod
    def indeterminate(
        cls,
        *,
        id: ComplianceAssessmentId,
        requirement_version_id: FacilityStandardRequirementVersionId,
        store_id: StoreId,
        assessed_at: AwareDatetime,
        assessed_by: str,
        reasons: tuple[str, ...],
        evidence_snapshots: tuple[EvidenceReferenceSnapshot, ...] = (),
        external_performance_summary_id: ExternalPerformanceSummaryId | None = None,
        group_assessment_id: GroupAssessmentId | None = None,
        verified_evidence_ids: tuple[str, ...] = (),
    ) -> Self:
        """根拠不足等により判定できない評価を生成する。"""
        return cls(
            id=id,
            requirement_version_id=requirement_version_id,
            store_id=store_id,
            result=ComplianceResult.INDETERMINATE,
            assessed_at=assessed_at,
            assessed_by=assessed_by,
            reasons=reasons,
            evidence_snapshots=evidence_snapshots,
            external_performance_summary_id=external_performance_summary_id,
            group_assessment_id=group_assessment_id,
            verified_evidence_ids=verified_evidence_ids,
        )

    def is_satisfied(self) -> bool:
        """充足と判定されたかを返す。判定不能・不足は充足として扱わない。"""
        return self.result is ComplianceResult.SATISFIED


class FacilityStandardNotificationKind(StrEnum):
    """施設基準の行政届出の種別。"""

    NEW = "new"
    CHANGE = "change"
    WITHDRAWAL = "withdrawal"


class FacilityStandardNotificationStatus(StrEnum):
    """届出の確認状態。preparing → submitted → confirmed が基本遷移である。"""

    PREPARING = "preparing"
    SUBMITTED = "submitted"
    CONFIRMED = "confirmed"
    CORRECTING = "correcting"
    WITHDRAWN = "withdrawn"


@dataclass(frozen=True, slots=True)
class FacilityStandardNotification:
    """提出時点の根拠スナップショットを固定する施設基準の行政届出。

    準備中は根拠を差し替えられるが、提出後は提出時点スナップショットを
    直接変更できない。訂正は補正として記録し、再提出時に新しいスナップショットで固定する。
    未確認・未評価・提出済みの段階では算定有効として扱わない。
    """

    id: FacilityStandardNotificationId
    kind: FacilityStandardNotificationKind
    status: FacilityStandardNotificationStatus
    store_id: StoreId
    requirement_version_id: FacilityStandardRequirementVersionId
    created_at: AwareDatetime
    assessment_id: ComplianceAssessmentId | None = None
    evidence_snapshots: tuple[EvidenceReferenceSnapshot, ...] = ()
    applicable_from: date | None = None
    applicable_to: date | None = None
    submitted_at: AwareDatetime | None = None
    confirmed_at: AwareDatetime | None = None
    withdrawn_at: AwareDatetime | None = None
    _history: tuple[str, ...] = field(default=(), repr=False)

    def __post_init__(self) -> None:
        if self.applicable_from is not None:
            _validate_period(
                self.applicable_from,
                self.applicable_to,
                label="届出の適用期間",
                field_name="applicable_to",
            )
        elif self.applicable_to is not None:
            raise InvalidFacilityStandardError(
                "適用終了日だけを指定できません。適用開始日も指定してください。",
                details={"field": "applicable_from"},
            )
        if self.status not in (
            FacilityStandardNotificationStatus.PREPARING,
            FacilityStandardNotificationStatus.WITHDRAWN,
        ):
            if not self.evidence_snapshots:
                raise InvalidFacilityStandardError(
                    "提出後の届出には提出時点の根拠スナップショットが必要です。",
                    details={"field": "evidence_snapshots"},
                )
            if self.submitted_at is None:
                raise InvalidFacilityStandardError(
                    "提出後の届出には提出日時が必要です。",
                    details={"field": "submitted_at"},
                )
        if self.status is FacilityStandardNotificationStatus.CONFIRMED:
            if self.confirmed_at is None:
                raise InvalidFacilityStandardError(
                    "確認済みの届出には確認日時が必要です。",
                    details={"field": "confirmed_at"},
                )
            if self.kind is FacilityStandardNotificationKind.WITHDRAWAL:
                raise InvalidFacilityStandardError(
                    "取下げ届出を確認済みとして算定適用することはできません。",
                    details={"field": "kind"},
                )

    @classmethod
    def draft(
        cls,
        *,
        id: FacilityStandardNotificationId,
        kind: FacilityStandardNotificationKind,
        store_id: StoreId,
        requirement_version_id: FacilityStandardRequirementVersionId,
        created_at: AwareDatetime,
        assessment_id: ComplianceAssessmentId | None = None,
        evidence_snapshots: tuple[EvidenceReferenceSnapshot, ...] = (),
        applicable_from: date | None = None,
        applicable_to: date | None = None,
    ) -> Self:
        """準備中の届出を生成する。評価・根拠は任意であり、算定有効にはならない。"""
        return cls(
            id=id,
            kind=kind,
            status=FacilityStandardNotificationStatus.PREPARING,
            store_id=store_id,
            requirement_version_id=requirement_version_id,
            created_at=created_at,
            assessment_id=assessment_id,
            evidence_snapshots=tuple(evidence_snapshots),
            applicable_from=applicable_from,
            applicable_to=applicable_to,
        )

    @property
    def history(self) -> tuple[str, ...]:
        """遷移履歴を返す（補正・取下げ等の記録）。"""
        return self._history

    def _require_status(
        self, allowed: tuple[FacilityStandardNotificationStatus, ...], *, action: str
    ) -> None:
        if self.status not in allowed:
            raise InvalidFacilityStandardError(
                f"{action}は現在の状態 ({self.status.value}) では実行できません。",
                details={
                    "notification_id": self.id.value,
                    "status": self.status.value,
                    "action": action,
                },
            )

    def revise_draft_evidence(
        self, evidence_snapshots: tuple[EvidenceReferenceSnapshot, ...]
    ) -> Self:
        """準備中の届出の根拠下書きを差し替える。提出後は直接変更できない。"""
        self._require_status(
            (FacilityStandardNotificationStatus.PREPARING,), action="根拠の差し替え"
        )
        return replace(self, evidence_snapshots=tuple(evidence_snapshots))

    def submit(
        self,
        *,
        submitted_at: AwareDatetime,
        evidence_snapshots: tuple[EvidenceReferenceSnapshot, ...] | None = None,
        assessment: ComplianceAssessment | None = None,
    ) -> Self:
        """準備中・補正中の届出を提出し、提出時点の根拠スナップショットを固定する。"""
        self._require_status(
            (
                FacilityStandardNotificationStatus.PREPARING,
                FacilityStandardNotificationStatus.CORRECTING,
            ),
            action="届出の提出",
        )
        if submitted_at.value < self.created_at.value:
            raise InvalidFacilityStandardError(
                "提出日時は作成日時以降を指定してください。",
                details={"field": "submitted_at"},
            )
        snapshots = (
            tuple(evidence_snapshots) if evidence_snapshots is not None else self.evidence_snapshots
        )
        if not snapshots:
            raise InvalidFacilityStandardError(
                "届出の提出には根拠スナップショットを1件以上指定してください。",
                details={"field": "evidence_snapshots"},
            )
        assessment_id = self.assessment_id
        if assessment is not None:
            if assessment.store_id != self.store_id:
                raise InvalidFacilityStandardError(
                    "評価の対象店舗が届出の店舗と一致しません。",
                    details={"field": "assessment"},
                )
            if assessment.requirement_version_id != self.requirement_version_id:
                raise InvalidFacilityStandardError(
                    "評価の要件版が届出の要件版と一致しません。",
                    details={"field": "assessment"},
                )
            if (
                self.kind is not FacilityStandardNotificationKind.WITHDRAWAL
                and not assessment.is_satisfied()
            ):
                raise InvalidFacilityStandardError(
                    "適合性評価が充足していないため届出を提出できません。",
                    details={"field": "assessment"},
                )
            assessment_id = assessment.id
        return replace(
            self,
            status=FacilityStandardNotificationStatus.SUBMITTED,
            evidence_snapshots=snapshots,
            assessment_id=assessment_id,
            submitted_at=submitted_at,
            confirmed_at=None,
            _history=self._history + ("submitted",),
        )

    def confirm(self, *, confirmed_at: AwareDatetime) -> Self:
        """提出済みの届出を、提出先の確認済みとして確定する。"""
        self._require_status((FacilityStandardNotificationStatus.SUBMITTED,), action="届出の確認")
        assert self.submitted_at is not None  # noqa: S101 - __post_init__ が保証する
        if confirmed_at.value < self.submitted_at.value:
            raise InvalidFacilityStandardError(
                "確認日時は提出日時以降を指定してください。",
                details={"field": "confirmed_at"},
            )
        if self.applicable_from is None and (
            self.kind is not FacilityStandardNotificationKind.WITHDRAWAL
        ):
            raise InvalidFacilityStandardError(
                "確認済みとするには届出の適用開始日が必要です。",
                details={"field": "applicable_from"},
            )
        return replace(
            self,
            status=FacilityStandardNotificationStatus.CONFIRMED,
            confirmed_at=confirmed_at,
            _history=self._history + ("confirmed",),
        )

    def begin_correction(self) -> Self:
        """提出済みの届出を補正中へ移す。再提出まで提出内容は固定される。"""
        self._require_status((FacilityStandardNotificationStatus.SUBMITTED,), action="補正の開始")
        return replace(
            self,
            status=FacilityStandardNotificationStatus.CORRECTING,
            _history=self._history + ("correction_started",),
        )

    def withdraw(self, *, withdrawn_at: AwareDatetime) -> Self:
        """準備中・提出済み・補正中の届出を取り下げる。"""
        self._require_status(
            (
                FacilityStandardNotificationStatus.PREPARING,
                FacilityStandardNotificationStatus.SUBMITTED,
                FacilityStandardNotificationStatus.CORRECTING,
            ),
            action="届出の取下げ",
        )
        if withdrawn_at.value < self.created_at.value:
            raise InvalidFacilityStandardError(
                "取下げ日時は作成日時以降を指定してください。",
                details={"field": "withdrawn_at"},
            )
        if self.status is FacilityStandardNotificationStatus.PREPARING:
            # 準備中の取下げは提出スナップショットを持たないため、履歴のみを持たせる。
            return replace(
                self,
                status=FacilityStandardNotificationStatus.WITHDRAWN,
                withdrawn_at=withdrawn_at,
                _history=self._history + ("withdrawn",),
            )
        return replace(
            self,
            status=FacilityStandardNotificationStatus.WITHDRAWN,
            withdrawn_at=withdrawn_at,
            confirmed_at=None,
            _history=self._history + ("withdrawn",),
        )

    def is_effective_for_billing(self, *, on_date: date | None = None) -> bool:
        """確認済みで適用期間内の届出だけを算定有効として扱う。

        準備中・提出済み・補正中・取下げ・未評価（assessment_id なし）・
        取下げ種別の届出は算定有効ではない。
        """
        if self.status is not FacilityStandardNotificationStatus.CONFIRMED:
            return False
        if self.kind is FacilityStandardNotificationKind.WITHDRAWAL:
            return False
        if self.assessment_id is None:
            return False
        if on_date is not None:
            if self.applicable_from is None or on_date < self.applicable_from:
                return False
            if self.applicable_to is not None and on_date >= self.applicable_to:
                return False
        return True


class SpecialDispensingBasicCategory(StrEnum):
    """令和8年度改定の特別調剤基本料の区分。"""

    SPECIAL_A = "special_a"
    SPECIAL_B = "special_b"
    OTHER = "other"


class TargetAddOn(StrEnum):
    """特別調剤基本料と連動する対象加算。"""

    REGIONAL_SUPPORT_1 = "regional_support_1"
    REGIONAL_SUPPORT_2 = "regional_support_2"
    REGIONAL_SUPPORT_3 = "regional_support_3"
    REGIONAL_SUPPORT_4 = "regional_support_4"
    REGIONAL_SUPPORT_5 = "regional_support_5"
    COLLABORATION_STRENGTHENING = "collaboration_strengthening"
    BIOSIMILAR = "biosimilar"
    HOME_CARE_1 = "home_care_1"
    HOME_CARE_2 = "home_care_2"


# 特別Bでは対象加算をすべて算定不可とする。
_SPECIAL_B_UNBILLABLE: frozenset[TargetAddOn] = frozenset(TargetAddOn)

# 特別Aでは所定点数の 10/100 とする加算。
_SPECIAL_A_TENTH_RATE: frozenset[TargetAddOn] = frozenset(
    {
        TargetAddOn.REGIONAL_SUPPORT_4,
        TargetAddOn.REGIONAL_SUPPORT_5,
        TargetAddOn.BIOSIMILAR,
        TargetAddOn.HOME_CARE_1,
        TargetAddOn.HOME_CARE_2,
    }
)


@dataclass(frozen=True, slots=True)
class AddOnBillingDecision:
    """対象加算の算定可否と所定点数に対する適用率。"""

    add_on: TargetAddOn
    billable: bool
    rate: Fraction

    def __post_init__(self) -> None:
        if self.billable and self.rate == 0:
            raise InvalidFacilityStandardError(
                "算定可能な加算の適用率は正の値である必要があります。",
                details={"field": "rate"},
            )
        if not self.billable and self.rate != 0:
            raise InvalidFacilityStandardError(
                "算定不可の加算の適用率は0である必要があります。",
                details={"field": "rate"},
            )


def evaluate_r8_special_basic_add_on_linkage(
    category: SpecialDispensingBasicCategory,
    add_on: TargetAddOn,
    *,
    related_institution_filed_infection_control: bool = False,
) -> AddOnBillingDecision:
    """令和8年度改定の特別調剤基本料A/Bと対象加算の連動を純粋判定する。

    - 特別B: 対象加算はすべて算定不可。
    - 特別A: 地域支援・医薬品供給対応体制加算4/5、バイオ後続品調剤体制加算、
      在宅薬学総合体制加算1/2は所定点数の 10/100。連携強化加算は、特定の関係
      医療機関が外来感染対策向上加算または感染対策向上加算を届出している場合に算定不可。
    - その他: 対象加算は通常どおり算定可能。
    """
    if category is SpecialDispensingBasicCategory.SPECIAL_B and add_on in _SPECIAL_B_UNBILLABLE:
        return AddOnBillingDecision(add_on=add_on, billable=False, rate=Fraction(0, 1))
    if category is SpecialDispensingBasicCategory.SPECIAL_A:
        if add_on in _SPECIAL_A_TENTH_RATE:
            return AddOnBillingDecision(add_on=add_on, billable=True, rate=Fraction(10, 100))
        if (
            add_on is TargetAddOn.COLLABORATION_STRENGTHENING
            and related_institution_filed_infection_control
        ):
            return AddOnBillingDecision(add_on=add_on, billable=False, rate=Fraction(0, 1))
    return AddOnBillingDecision(add_on=add_on, billable=True, rate=Fraction(1, 1))


def evaluate_r8_special_basic_linkages(
    category: SpecialDispensingBasicCategory,
    add_ons: tuple[TargetAddOn, ...],
    *,
    related_institution_filed_infection_control: bool = False,
) -> tuple[AddOnBillingDecision, ...]:
    """複数対象加算について令和8年度改定の連動判定をまとめて返す。"""
    return tuple(
        evaluate_r8_special_basic_add_on_linkage(
            category,
            add_on,
            related_institution_filed_infection_control=(
                related_institution_filed_infection_control
            ),
        )
        for add_on in add_ons
    )
