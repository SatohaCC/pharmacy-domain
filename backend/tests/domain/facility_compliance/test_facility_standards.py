"""施設基準の要件版・適合性評価・届出と令和8年度改定連動ルールの単体テスト。"""

from datetime import UTC, date, datetime
from decimal import Decimal
from fractions import Fraction

import pytest

from app.domain.facility_compliance.entities import (
    ComplianceAssessment,
    ExternalPerformanceSummary,
    FacilityStandardNotification,
    FacilityStandardRequirementVersion,
)
from app.domain.facility_compliance.exceptions import InvalidFacilityStandardError
from app.domain.facility_compliance.history import EvidenceReferenceSnapshot
from app.domain.facility_compliance.identifiers import (
    ComplianceAssessmentId,
    ExternalPerformanceSummaryId,
    FacilityStandardNotificationId,
    FacilityStandardRequirementVersionId,
)
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.facility_compliance.services import (
    evaluate_r8_special_basic_add_on_linkage,
    evaluate_r8_special_basic_linkages,
)
from app.domain.facility_compliance.value_objects import (
    ComplianceResult,
    FacilityStandardNotificationKind,
    FacilityStandardNotificationStatus,
    SpecialDispensingBasicCategory,
    TargetAddOn,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId

_SB = SpecialDispensingBasicCategory.SPECIAL_B
_SA = SpecialDispensingBasicCategory.SPECIAL_A
_OTHER = SpecialDispensingBasicCategory.OTHER
_RS1 = TargetAddOn.REGIONAL_SUPPORT_1
_RS4 = TargetAddOn.REGIONAL_SUPPORT_4
_RS5 = TargetAddOn.REGIONAL_SUPPORT_5
_COLLAB = TargetAddOn.COLLABORATION_STRENGTHENING
_BIO = TargetAddOn.BIOSIMILAR
_HC1 = TargetAddOn.HOME_CARE_1
_HC2 = TargetAddOn.HOME_CARE_2
_ZERO = Fraction(0)
_TENTH = Fraction(10, 100)
_FULL = Fraction(1)
_DEFAULT_ASSESSMENT_ID = ComplianceAssessmentId("assess-001")


def _at(raw: str) -> AwareDatetime:
    return AwareDatetime(datetime.fromisoformat(raw))


def _snapshot(ref: str = "evidence-1") -> EvidenceReferenceSnapshot:
    return EvidenceReferenceSnapshot(source_ref=ref, captured_at=_at("2026-04-01T00:00:00+00:00"))


def _requirement() -> FacilityStandardRequirementVersion:
    return FacilityStandardRequirementVersion(
        id=FacilityStandardRequirementVersionId("req-r8-001"),
        regime_version=ReimbursementRegimeVersion("2026-04"),
        standard_code="dispensing-basic",
        applicable_from=date(2026, 4, 1),
        applicable_to=date(2027, 4, 1),
    )


def _assessment(kind: str = "satisfied") -> ComplianceAssessment:
    assessment_id = ComplianceAssessmentId("assess-001")
    requirement_id = FacilityStandardRequirementVersionId("req-r8-001")
    store_id = StoreId("store-1")
    assessed_at = _at("2026-04-02T00:00:00+00:00")
    snapshots = (_snapshot(),)
    if kind == "satisfied":
        return ComplianceAssessment.satisfied(
            id=assessment_id,
            requirement_version_id=requirement_id,
            store_id=store_id,
            assessed_at=assessed_at,
            assessed_by="manager-1",
            evidence_snapshots=snapshots,
        )
    if kind == "insufficient":
        return ComplianceAssessment.insufficient(
            id=assessment_id,
            requirement_version_id=requirement_id,
            store_id=store_id,
            assessed_at=assessed_at,
            assessed_by="manager-1",
            reasons=("必須研修の実績が不足",),
            evidence_snapshots=snapshots,
        )
    return ComplianceAssessment.indeterminate(
        id=assessment_id,
        requirement_version_id=requirement_id,
        store_id=store_id,
        assessed_at=assessed_at,
        assessed_by="manager-1",
        reasons=("外部実績の根拠が未確認",),
        evidence_snapshots=snapshots,
    )


def _draft(
    *,
    kind: FacilityStandardNotificationKind = FacilityStandardNotificationKind.NEW,
    assessment_id: ComplianceAssessmentId | None = _DEFAULT_ASSESSMENT_ID,
) -> FacilityStandardNotification:
    return FacilityStandardNotification.draft(
        id=FacilityStandardNotificationId("notif-001"),
        kind=kind,
        store_id=StoreId("store-1"),
        requirement_version_id=FacilityStandardRequirementVersionId("req-r8-001"),
        created_at=_at("2026-04-03T00:00:00+00:00"),
        assessment_id=assessment_id,
        applicable_from=date(2026, 5, 1),
        applicable_to=date(2027, 4, 1),
    )


def _submitted() -> FacilityStandardNotification:
    return _draft().submit(
        submitted_at=_at("2026-04-10T00:00:00+00:00"),
        evidence_snapshots=(_snapshot("evidence-submitted-1"),),
        assessment=_assessment("satisfied"),
    )


@pytest.mark.parametrize(
    ("category", "add_on", "filed", "billable", "rate"),
    [
        # 特別B: 対象加算はすべて算定不可。
        (_SB, _RS1, False, False, _ZERO),
        (_SB, _RS4, False, False, _ZERO),
        (_SB, _COLLAB, False, False, _ZERO),
        (_SB, _BIO, False, False, _ZERO),
        (_SB, _HC1, False, False, _ZERO),
        (_SB, _HC2, False, False, _ZERO),
        # 特別A: 10/100 とする加算。
        (_SA, _RS4, False, True, _TENTH),
        (_SA, _RS5, False, True, _TENTH),
        (_SA, _BIO, False, True, _TENTH),
        (_SA, _HC1, False, True, _TENTH),
        (_SA, _HC2, False, True, _TENTH),
        # 特別A: 連携強化は関係医療機関の感染対策届出の有無で変わる。
        (_SA, _COLLAB, True, False, _ZERO),
        (_SA, _COLLAB, False, True, _FULL),
        # 特別A: 対象外の地域支援1〜3は通常どおり。
        (_SA, _RS1, False, True, _FULL),
        # その他: すべて通常どおり。
        (_OTHER, _BIO, True, True, _FULL),
        (_OTHER, _COLLAB, True, True, _FULL),
    ],
)
def test_r8_special_basic_linkage_matrix(
    category: SpecialDispensingBasicCategory,
    add_on: TargetAddOn,
    filed: bool,
    billable: bool,
    rate: Fraction,
) -> None:
    decision = evaluate_r8_special_basic_add_on_linkage(
        category, add_on, related_institution_filed_infection_control=filed
    )
    assert decision.add_on is add_on
    assert decision.billable is billable
    assert decision.rate == rate


def test_r8_special_basic_linkages_batch() -> None:
    decisions = evaluate_r8_special_basic_linkages(
        SpecialDispensingBasicCategory.SPECIAL_A,
        (TargetAddOn.BIOSIMILAR, TargetAddOn.REGIONAL_SUPPORT_5),
    )
    assert [d.rate for d in decisions] == [Fraction(1, 10), Fraction(1, 10)]


def test_requirement_version_period_and_validation() -> None:
    req = _requirement()
    assert req.is_applicable_on(date(2026, 4, 1)) is True
    assert req.is_applicable_on(date(2027, 4, 1)) is False
    assert req.is_applicable_on(date(2026, 3, 31)) is False
    with pytest.raises(InvalidFacilityStandardError):
        FacilityStandardRequirementVersion(
            id=FacilityStandardRequirementVersionId("req-bad"),
            regime_version=ReimbursementRegimeVersion("2026-04"),
            standard_code="dispensing-basic",
            applicable_from=date(2027, 4, 1),
            applicable_to=date(2026, 4, 1),
        )


def test_external_performance_summary_values_and_validation() -> None:
    confirmed = AwareDatetime(datetime(2026, 4, 1, tzinfo=UTC))
    summary = ExternalPerformanceSummary(
        id=ExternalPerformanceSummaryId("eps-001"),
        store_id=StoreId("store-1"),
        target_period_start=date(2025, 4, 1),
        target_period_end=date(2026, 3, 31),
        source_note="譲受元薬局の月次実績報告",
        confirmed_at=confirmed,
        summary_values=(("rx_count", Decimal("1200")),),
    )
    assert summary.value_for("rx_count") == Decimal("1200")
    assert summary.value_for("missing") is None
    with pytest.raises(InvalidFacilityStandardError):
        ExternalPerformanceSummary(
            id=ExternalPerformanceSummaryId("eps-002"),
            store_id=StoreId("store-1"),
            target_period_start=date(2026, 3, 31),
            target_period_end=date(2025, 4, 1),
            source_note="出典",
            confirmed_at=confirmed,
        )
    with pytest.raises(InvalidFacilityStandardError):
        ExternalPerformanceSummary(
            id=ExternalPerformanceSummaryId("eps-003"),
            store_id=StoreId("store-1"),
            target_period_start=date(2025, 4, 1),
            target_period_end=date(2026, 3, 31),
            source_note="出典",
            confirmed_at=confirmed,
            summary_values=(("rx_count", Decimal("1")), ("rx_count", Decimal("2"))),
        )


def test_assessment_indeterminate_and_insufficient_require_reasons() -> None:
    assert _assessment("indeterminate").result is ComplianceResult.INDETERMINATE
    assert _assessment("insufficient").is_satisfied() is False
    with pytest.raises(InvalidFacilityStandardError):
        ComplianceAssessment.indeterminate(
            id=ComplianceAssessmentId("assess-bad"),
            requirement_version_id=FacilityStandardRequirementVersionId("req-r8-001"),
            store_id=StoreId("store-1"),
            assessed_at=_at("2026-04-02T00:00:00+00:00"),
            assessed_by="manager-1",
            reasons=(),
        )
    with pytest.raises(InvalidFacilityStandardError):
        ComplianceAssessment(
            id=ComplianceAssessmentId("assess-bad2"),
            requirement_version_id=FacilityStandardRequirementVersionId("req-r8-001"),
            store_id=StoreId("store-1"),
            result=ComplianceResult.SATISFIED,
            assessed_at=_at("2026-04-02T00:00:00+00:00"),
            assessed_by="manager-1",
            reasons=("充足なのに理由がある",),
        )


def test_notification_happy_path_preparing_submitted_confirmed() -> None:
    draft = _draft()
    assert draft.status is FacilityStandardNotificationStatus.PREPARING
    assert draft.is_effective_for_billing() is False
    submitted = _submitted()
    assert submitted.status is FacilityStandardNotificationStatus.SUBMITTED
    assert submitted.is_effective_for_billing() is False
    confirmed = submitted.confirm(confirmed_at=_at("2026-04-20T00:00:00+00:00"))
    assert confirmed.status is FacilityStandardNotificationStatus.CONFIRMED
    assert confirmed.is_effective_for_billing() is True
    assert confirmed.is_effective_for_billing(on_date=date(2026, 5, 1)) is True
    assert confirmed.is_effective_for_billing(on_date=date(2026, 4, 30)) is False
    assert confirmed.is_effective_for_billing(on_date=date(2027, 4, 1)) is False
    assert confirmed.history == ("submitted", "confirmed")


def test_notification_correction_and_withdrawal_flow() -> None:
    submitted = _submitted()
    correcting = submitted.begin_correction()
    assert correcting.status is FacilityStandardNotificationStatus.CORRECTING
    assert correcting.is_effective_for_billing() is False
    # 補正中も提出時点スナップショットは保持される。
    assert correcting.evidence_snapshots == submitted.evidence_snapshots
    resubmitted = correcting.submit(
        submitted_at=_at("2026-04-15T00:00:00+00:00"),
        evidence_snapshots=(_snapshot("evidence-corrected-1"),),
    )
    assert resubmitted.status is FacilityStandardNotificationStatus.SUBMITTED
    assert resubmitted.evidence_snapshots[0].source_ref == "evidence-corrected-1"
    withdrawn = resubmitted.withdraw(withdrawn_at=_at("2026-04-16T00:00:00+00:00"))
    assert withdrawn.status is FacilityStandardNotificationStatus.WITHDRAWN
    assert withdrawn.is_effective_for_billing() is False
    assert "correction_started" in withdrawn.history
    assert "withdrawn" in withdrawn.history


def test_notification_rejects_invalid_transitions() -> None:
    draft = _draft()
    with pytest.raises(InvalidFacilityStandardError):
        draft.confirm(confirmed_at=_at("2026-04-20T00:00:00+00:00"))
    with pytest.raises(InvalidFacilityStandardError):
        draft.begin_correction()
    with pytest.raises(InvalidFacilityStandardError):
        draft.submit(submitted_at=_at("2026-04-10T00:00:00+00:00"))
    submitted = _submitted()
    with pytest.raises(InvalidFacilityStandardError):
        submitted.submit(
            submitted_at=_at("2026-04-11T00:00:00+00:00"),
            evidence_snapshots=(_snapshot(),),
        )
    confirmed = submitted.confirm(confirmed_at=_at("2026-04-20T00:00:00+00:00"))
    with pytest.raises(InvalidFacilityStandardError):
        confirmed.withdraw(withdrawn_at=_at("2026-04-21T00:00:00+00:00"))
    with pytest.raises(InvalidFacilityStandardError):
        confirmed.begin_correction()
    with pytest.raises(InvalidFacilityStandardError):
        withdrawn = submitted.withdraw(withdrawn_at=_at("2026-04-21T00:00:00+00:00"))
        withdrawn.confirm(confirmed_at=_at("2026-04-22T00:00:00+00:00"))


def test_submitted_evidence_is_frozen_after_evidence_correction() -> None:
    submitted = _submitted()
    original = submitted.evidence_snapshots
    # 提出後の直接差し替えは拒否され、元のスナップショットは不変である。
    with pytest.raises(InvalidFacilityStandardError):
        submitted.revise_draft_evidence((_snapshot("evidence-after-submit"),))
    assert submitted.evidence_snapshots == original
    assert submitted.evidence_snapshots[0].source_ref == "evidence-submitted-1"
    # 準備中の差し替えは許可される。
    revised = _draft().revise_draft_evidence((_snapshot("evidence-draft-2"),))
    assert revised.evidence_snapshots[0].source_ref == "evidence-draft-2"
    # 別途訂正された評価を作成しても提出済みスナップショットは暗黙変更されない。
    _ = _assessment("insufficient")
    assert submitted.evidence_snapshots == original


def test_unconfirmed_unevaluated_and_indeterminate_are_not_effective() -> None:
    # 未評価（assessment_id なし）の届出は算定有効ではない。
    unevaluated = _draft(assessment_id=None).submit(
        submitted_at=_at("2026-04-10T00:00:00+00:00"),
        evidence_snapshots=(_snapshot(),),
    )
    assert unevaluated.is_effective_for_billing() is False
    confirmed_unevaluated = unevaluated.confirm(confirmed_at=_at("2026-04-20T00:00:00+00:00"))
    assert confirmed_unevaluated.is_effective_for_billing() is False
    # 判定不能の評価は充足として扱われない。
    indeterminate = _assessment("indeterminate")
    assert indeterminate.is_satisfied() is False
    assert indeterminate.result is ComplianceResult.INDETERMINATE


def test_withdrawal_kind_is_never_effective() -> None:
    draft = _draft(kind=FacilityStandardNotificationKind.WITHDRAWAL)
    submitted = draft.submit(
        submitted_at=_at("2026-04-10T00:00:00+00:00"),
        evidence_snapshots=(_snapshot(),),
    )
    assert submitted.is_effective_for_billing() is False
    with pytest.raises(InvalidFacilityStandardError):
        submitted.confirm(confirmed_at=_at("2026-04-20T00:00:00+00:00"))
