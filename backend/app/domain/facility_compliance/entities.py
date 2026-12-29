"""報酬算定上の同一グループ判定の集約。"""

from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from typing import Self

from app.domain.corporate.identifiers import CorporationId
from app.domain.facility_compliance.exceptions import (
    InvalidFacilityStandardError,
    InvalidGroupAssessmentError,
    InvalidPeriodicReportError,
)
from app.domain.facility_compliance.history import EvidenceReferenceSnapshot
from app.domain.facility_compliance.identifiers import (
    ComplianceAssessmentId,
    ExternalPerformanceSummaryId,
    FacilityStandardNotificationId,
    FacilityStandardRequirementVersionId,
    GroupAssessmentId,
    MedicalSafetyInspectionId,
    PeriodicRegulatoryReportId,
)
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.facility_compliance.services import resolve_same_group_with_evidences
from app.domain.facility_compliance.value_objects import (
    ComplianceResult,
    CorporateRelationEvidence,
    FacilityStandardNotificationKind,
    FacilityStandardNotificationStatus,
    GroupAssessmentStatus,
    MedicalSafetyInspectionItem,
    MedicalSafetyInspectionItemResult,
    PeriodicReportKind,
    PeriodicReportStatus,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId


@dataclass(frozen=True, slots=True)
class GroupAssessment:
    """版・基準日・対象法人・根拠・結果を固定する同一グループ判定。"""

    id: GroupAssessmentId
    regime_version: ReimbursementRegimeVersion
    basis_date: date
    targets: frozenset[CorporationId]
    evidences: tuple[CorporateRelationEvidence, ...]
    members: frozenset[CorporationId]
    status: GroupAssessmentStatus
    created_at: AwareDatetime
    confirmed_at: AwareDatetime | None = None
    confirmed_by: str | None = None

    @classmethod
    def draft(
        cls,
        *,
        id: GroupAssessmentId,
        regime_version: ReimbursementRegimeVersion,
        basis_date: date,
        targets: frozenset[CorporationId],
        evidences: tuple[CorporateRelationEvidence, ...],
        created_at: AwareDatetime,
    ) -> Self:
        """判定の下書きを生成し、到達可能な結果メンバーを導出する。"""
        if not targets:
            raise InvalidGroupAssessmentError(
                "対象法人を1件以上指定してください。",
                details={"field": "targets"},
            )
        members, used_evidences = resolve_same_group_with_evidences(
            targets, evidences, basis_date=basis_date
        )
        return cls(
            id=id,
            regime_version=regime_version,
            basis_date=basis_date,
            targets=targets,
            evidences=used_evidences,
            members=members,
            status=GroupAssessmentStatus.DRAFT,
            created_at=created_at,
        )

    def confirm(self, *, confirmed_by: str, confirmed_at: AwareDatetime) -> Self:
        """下書きを確定し、以後不変とする。"""
        if self.status != GroupAssessmentStatus.DRAFT:
            raise InvalidGroupAssessmentError(
                "確定済みの判定は変更できません。再評価は別レコードとして登録してください。",
                details={"assessment_id": self.id.value},
            )
        if not confirmed_by.strip():
            raise InvalidGroupAssessmentError(
                "確定者を指定してください。",
                details={"field": "confirmed_by"},
            )
        if confirmed_at.value < self.created_at.value:
            raise InvalidGroupAssessmentError(
                "確定日時は作成日時以降を指定してください。",
                details={"field": "confirmed_at"},
            )
        return replace(
            self,
            status=GroupAssessmentStatus.CONFIRMED,
            confirmed_by=confirmed_by.strip(),
            confirmed_at=confirmed_at,
        )


# 以下は `periodic.py` からの逐語移設である。例外型が異なるためヘルパー名に `_report` を付す。
_MAX_REPORT_TEXT_LENGTH = 512
_MAX_REPORT_REF_LENGTH = 512


def _require_non_blank_report(
    value: str, *, label: str, field_name: str, max_length: int = _MAX_REPORT_TEXT_LENGTH
) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise InvalidPeriodicReportError(
            f"{label}は空白を含まない文字列で指定してください。",
            details={"field": field_name},
        )
    if len(value) > max_length:
        raise InvalidPeriodicReportError(
            f"{label}は {max_length} 文字以内で指定してください。",
            details={"field": field_name},
        )
    return value


def _validate_report_refs(refs: tuple[str, ...], *, label: str, field_name: str) -> tuple[str, ...]:
    normalized = tuple(
        _require_non_blank_report(
            ref, label=label, field_name=field_name, max_length=_MAX_REPORT_REF_LENGTH
        )
        for ref in refs
    )
    if len(set(normalized)) != len(normalized):
        raise InvalidPeriodicReportError(
            f"{label}は重複できません。",
            details={"field": field_name},
        )
    return normalized


def _validate_report_period(start: date, end: date, *, label: str, field_name: str) -> None:
    if end < start:
        raise InvalidPeriodicReportError(
            f"{label}の終了日は開始日以降を指定してください。",
            details={"field": field_name},
        )


@dataclass(frozen=True, slots=True)
class PeriodicRegulatoryReport:
    """報告種別・対象期間・提出先ごとに提出控えと状態遷移を記録する定期行政報告。

    提出控えは提出時点で固定され、提出後は直接変更できない。
    差戻し後は新しい提出控えで再提出する。提出控えがない報告は受理済みにはしない。
    """

    id: PeriodicRegulatoryReportId
    kind: PeriodicReportKind
    status: PeriodicReportStatus
    store_id: StoreId
    target_period_start: date
    target_period_end: date
    submission_deadline: date
    recipient: str
    created_at: AwareDatetime
    submission_copy_refs: tuple[str, ...] = ()
    submitted_at: AwareDatetime | None = None
    accepted_at: AwareDatetime | None = None
    returned_at: AwareDatetime | None = None
    return_reason: str | None = None
    _history: tuple[str, ...] = field(default=(), repr=False)

    def __post_init__(self) -> None:
        _validate_report_period(
            self.target_period_start,
            self.target_period_end,
            label="対象期間",
            field_name="target_period_end",
        )
        _require_non_blank_report(self.recipient, label="提出先", field_name="recipient")
        object.__setattr__(
            self,
            "submission_copy_refs",
            _validate_report_refs(
                tuple(self.submission_copy_refs),
                label="提出控え参照",
                field_name="submission_copy_refs",
            ),
        )
        if self.submission_deadline < self.target_period_start:
            raise InvalidPeriodicReportError(
                "提出期限は対象期間の開始日以降を指定してください。",
                details={"field": "submission_deadline"},
            )
        if self.status in (
            PeriodicReportStatus.SUBMITTED,
            PeriodicReportStatus.ACCEPTED,
            PeriodicReportStatus.RETURNED,
        ):
            if not self.submission_copy_refs:
                raise InvalidPeriodicReportError(
                    "提出後の報告には提出控えが必要です。",
                    details={"field": "submission_copy_refs"},
                )
            if self.submitted_at is None:
                raise InvalidPeriodicReportError(
                    "提出後の報告には提出日時が必要です。",
                    details={"field": "submitted_at"},
                )
        if self.status is PeriodicReportStatus.ACCEPTED and self.accepted_at is None:
            raise InvalidPeriodicReportError(
                "受理済みの報告には受理日時が必要です。",
                details={"field": "accepted_at"},
            )
        if self.status is PeriodicReportStatus.RETURNED and self.returned_at is None:
            raise InvalidPeriodicReportError(
                "差戻し済みの報告には差戻し日時が必要です。",
                details={"field": "returned_at"},
            )
        if self.status is PeriodicReportStatus.RETURNED and (
            self.return_reason is None or not self.return_reason.strip()
        ):
            raise InvalidPeriodicReportError(
                "差戻しには差戻し理由が必要です。",
                details={"field": "return_reason"},
            )

    @classmethod
    def draft(
        cls,
        *,
        id: PeriodicRegulatoryReportId,
        kind: PeriodicReportKind,
        store_id: StoreId,
        target_period_start: date,
        target_period_end: date,
        submission_deadline: date,
        recipient: str,
        created_at: AwareDatetime,
        submission_copy_refs: tuple[str, ...] = (),
    ) -> Self:
        """準備中の定期行政報告を生成する。提出前は受理済みとして扱わない。"""
        return cls(
            id=id,
            kind=kind,
            status=PeriodicReportStatus.PREPARING,
            store_id=store_id,
            target_period_start=target_period_start,
            target_period_end=target_period_end,
            submission_deadline=submission_deadline,
            recipient=recipient,
            created_at=created_at,
            submission_copy_refs=tuple(submission_copy_refs),
        )

    @property
    def history(self) -> tuple[str, ...]:
        """遷移履歴を返す（提出・受理・差戻し・再提出の記録）。"""
        return self._history

    def _require_status(self, allowed: tuple[PeriodicReportStatus, ...], *, action: str) -> None:
        if self.status not in allowed:
            raise InvalidPeriodicReportError(
                f"{action}は現在の状態 ({self.status.value}) では実行できません。",
                details={
                    "report_id": self.id.value,
                    "status": self.status.value,
                    "action": action,
                },
            )

    def submit(
        self,
        *,
        submitted_at: AwareDatetime,
        submission_copy_refs: tuple[str, ...] | None = None,
    ) -> Self:
        """準備中・差戻し中の報告を提出し、提出控えを固定する。"""
        self._require_status(
            (PeriodicReportStatus.PREPARING, PeriodicReportStatus.RETURNED),
            action="報告の提出",
        )
        if submitted_at.value < self.created_at.value:
            raise InvalidPeriodicReportError(
                "提出日時は作成日時以降を指定してください。",
                details={"field": "submitted_at"},
            )
        refs = (
            _validate_report_refs(
                tuple(submission_copy_refs),
                label="提出控え参照",
                field_name="submission_copy_refs",
            )
            if submission_copy_refs is not None
            else tuple(self.submission_copy_refs)
        )
        if not refs:
            raise InvalidPeriodicReportError(
                "報告の提出には提出控えを1件以上指定してください。",
                details={"field": "submission_copy_refs"},
            )
        is_resubmit = self.status is PeriodicReportStatus.RETURNED
        return replace(
            self,
            status=PeriodicReportStatus.SUBMITTED,
            submission_copy_refs=refs,
            submitted_at=submitted_at,
            accepted_at=None,
            returned_at=None,
            return_reason=None,
            _history=(*self._history, "resubmitted" if is_resubmit else "submitted"),
        )

    def accept(self, *, accepted_at: AwareDatetime) -> Self:
        """提出済みの報告を提出先の受理済みとして確定する。"""
        self._require_status((PeriodicReportStatus.SUBMITTED,), action="報告の受理")
        assert self.submitted_at is not None  # __post_init__ が保証する
        if accepted_at.value < self.submitted_at.value:
            raise InvalidPeriodicReportError(
                "受理日時は提出日時以降を指定してください。",
                details={"field": "accepted_at"},
            )
        if not self.submission_copy_refs:
            raise InvalidPeriodicReportError(
                "提出控えがない報告を受理済みとして扱えません。",
                details={"field": "submission_copy_refs"},
            )
        return replace(
            self,
            status=PeriodicReportStatus.ACCEPTED,
            accepted_at=accepted_at,
            _history=(*self._history, "accepted"),
        )

    def return_for_correction(self, *, returned_at: AwareDatetime, return_reason: str) -> Self:
        """提出済みの報告を差戻し、差戻し理由を記録する。再提出まで提出控えは固定される。"""
        self._require_status((PeriodicReportStatus.SUBMITTED,), action="報告の差戻し")
        assert self.submitted_at is not None  # __post_init__ が保証する
        if returned_at.value < self.submitted_at.value:
            raise InvalidPeriodicReportError(
                "差戻し日時は提出日時以降を指定してください。",
                details={"field": "returned_at"},
            )
        reason = _require_non_blank_report(
            return_reason, label="差戻し理由", field_name="return_reason"
        )
        return replace(
            self,
            status=PeriodicReportStatus.RETURNED,
            returned_at=returned_at,
            return_reason=reason,
            _history=(*self._history, "returned"),
        )

    def is_accepted(self) -> bool:
        """受理済みとして扱えるかを返す。提出控えがない報告は受理済みにしない。"""
        return self.status is PeriodicReportStatus.ACCEPTED and bool(self.submission_copy_refs)


@dataclass(frozen=True, slots=True)
class MedicalSafetyInspection:
    """店舗ごと・対象期間ごとの医療安全点検結果の固定記録。

    医療安全管理指針（``guideline_ref``）と手順書（``procedure_refs``）に対する
    点検項目の結果を記録し、後日の訂正で記録内容を暗黙に変更しない。
    """

    id: MedicalSafetyInspectionId
    store_id: StoreId
    target_period_start: date
    target_period_end: date
    inspected_at: AwareDatetime
    inspected_by: str
    guideline_ref: str
    items: tuple[MedicalSafetyInspectionItem, ...]
    procedure_refs: tuple[str, ...] = ()
    findings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _validate_report_period(
            self.target_period_start,
            self.target_period_end,
            label="対象期間",
            field_name="target_period_end",
        )
        _require_non_blank_report(self.inspected_by, label="点検者", field_name="inspected_by")
        _require_non_blank_report(
            self.guideline_ref, label="医療安全管理指針", field_name="guideline_ref"
        )
        object.__setattr__(
            self,
            "procedure_refs",
            _validate_report_refs(
                tuple(self.procedure_refs),
                label="手順書参照",
                field_name="procedure_refs",
            ),
        )
        object.__setattr__(
            self,
            "findings",
            tuple(
                _require_non_blank_report(finding, label="所見", field_name="findings")
                for finding in self.findings
            ),
        )
        items = tuple(self.items)
        if not items:
            raise InvalidPeriodicReportError(
                "医療安全点検には点検項目を1件以上指定してください。",
                details={"field": "items"},
            )
        codes = [item.item_code for item in items]
        if len(set(codes)) != len(codes):
            raise InvalidPeriodicReportError(
                "点検項目コードは重複できません。",
                details={"field": "items"},
            )
        object.__setattr__(self, "items", items)

    def has_non_compliance(self) -> bool:
        """不適合の点検項目が1件以上あるかを返す。"""
        return any(
            item.result is MedicalSafetyInspectionItemResult.NON_COMPLIANT for item in self.items
        )

    def non_compliant_items(self) -> tuple[MedicalSafetyInspectionItem, ...]:
        """不適合の点検項目だけを返す。"""
        return tuple(
            item
            for item in self.items
            if item.result is MedicalSafetyInspectionItemResult.NON_COMPLIANT
        )


# 以下は `standards.py` からの逐語移設である。例外型が異なるためヘルパー名に `_standard` を付す。
_MAX_STANDARD_CODE_LENGTH = 128
_MAX_STANDARD_TEXT_LENGTH = 512


def _require_non_blank_standard(value: str, *, label: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise InvalidFacilityStandardError(
            f"{label}は空白を含まない文字列で指定してください。",
            details={"field": field_name},
        )
    if len(value) > _MAX_STANDARD_TEXT_LENGTH:
        raise InvalidFacilityStandardError(
            f"{label}は {_MAX_STANDARD_TEXT_LENGTH} 文字以内で指定してください。",
            details={"field": field_name},
        )
    return value


def _validate_standard_period(
    start: date, end: date | None, *, label: str, field_name: str
) -> None:
    if end is not None and end < start:
        raise InvalidFacilityStandardError(
            f"{label}の終了日は開始日以降を指定してください。",
            details={"field": field_name},
        )


def _validate_assessment_reasons(
    result: ComplianceResult, reasons: tuple[str, ...]
) -> tuple[str, ...]:
    normalized = tuple(
        _require_non_blank_standard(reason, label="判定理由", field_name="reasons")
        for reason in reasons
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
class FacilityStandardRequirementVersion:
    """制度版・識別子・適用期間で固定する施設基準要件の版。"""

    id: FacilityStandardRequirementVersionId
    regime_version: ReimbursementRegimeVersion
    standard_code: str
    applicable_from: date
    applicable_to: date | None = None

    def __post_init__(self) -> None:
        _require_non_blank_standard(
            self.standard_code, label="基準コード", field_name="standard_code"
        )
        if len(self.standard_code) > _MAX_STANDARD_CODE_LENGTH:
            raise InvalidFacilityStandardError(
                f"基準コードは {_MAX_STANDARD_CODE_LENGTH} 文字以内で指定してください。",
                details={"field": "standard_code"},
            )
        _validate_standard_period(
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
        _validate_standard_period(
            self.target_period_start,
            self.target_period_end,
            label="外部実績の対象期間",
            field_name="target_period_end",
        )
        _require_non_blank_standard(self.source_note, label="出典メモ", field_name="source_note")
        seen: set[str] = set()
        for key, value in self.summary_values:
            _require_non_blank_standard(key, label="実績項目キー", field_name="summary_values")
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
        _require_non_blank_standard(self.assessed_by, label="判定者", field_name="assessed_by")
        object.__setattr__(self, "reasons", _validate_assessment_reasons(self.result, self.reasons))
        for evidence_id in self.verified_evidence_ids:
            _require_non_blank_standard(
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
            _validate_standard_period(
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
            _history=(*self._history, "submitted"),
        )

    def confirm(self, *, confirmed_at: AwareDatetime) -> Self:
        """提出済みの届出を、提出先の確認済みとして確定する。"""
        self._require_status((FacilityStandardNotificationStatus.SUBMITTED,), action="届出の確認")
        assert self.submitted_at is not None  # __post_init__ が保証する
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
            _history=(*self._history, "confirmed"),
        )

    def begin_correction(self) -> Self:
        """提出済みの届出を補正中へ移す。再提出まで提出内容は固定される。"""
        self._require_status((FacilityStandardNotificationStatus.SUBMITTED,), action="補正の開始")
        return replace(
            self,
            status=FacilityStandardNotificationStatus.CORRECTING,
            _history=(*self._history, "correction_started"),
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
                _history=(*self._history, "withdrawn"),
            )
        return replace(
            self,
            status=FacilityStandardNotificationStatus.WITHDRAWN,
            withdrawn_at=withdrawn_at,
            confirmed_at=None,
            _history=(*self._history, "withdrawn"),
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
