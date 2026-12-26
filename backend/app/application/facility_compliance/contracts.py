"""施設基準・同一グループ判定の公開入出力契約。"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Protocol

GroupAssessmentStatusLiteral = Literal["draft", "confirmed"]


@dataclass(frozen=True, slots=True)
class ConfirmGroupAssessmentInput:
    """同一グループ判定の確定入力。"""

    regime_version: str
    basis_date: date
    target_corporation_ids: tuple[str, ...]
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class GroupAssessmentItem:
    """同一グループ判定の公開読取結果。"""

    id: str
    regime_version: str
    basis_date: date
    target_corporation_ids: tuple[str, ...]
    member_corporation_ids: tuple[str, ...]
    status: GroupAssessmentStatusLiteral
    created_at: datetime
    confirmed_at: datetime | None = None
    confirmed_by: str | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ListGroupAssessmentsQuery:
    """判定履歴の絞込条件。"""

    regime_version: str | None = None
    basis_date: date | None = None
    corporation_id: str | None = None


@dataclass(frozen=True, slots=True)
class FourPointSetView:
    """調剤実施日時点の4点セット。"""

    store_id: str
    as_of: date
    recorded_as_of: datetime | None
    opener_corporation_id: str
    opener_corporation_name: str
    managing_pharmacist_staff_id: str | None
    managing_pharmacist_name: str | None
    insurance_pharmacy_code: str | None
    confirmed_facility_standards: tuple[str, ...]


class GroupAssessmentCommandPort(Protocol):
    """同一グループ判定の確定を実行する。"""

    def confirm_assessment(
        self,
        data: ConfirmGroupAssessmentInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> GroupAssessmentItem: ...


NotificationKindLiteral = Literal["new", "change", "withdrawal"]
NotificationStatusLiteral = Literal[
    "preparing", "submitted", "confirmed", "correcting", "withdrawn"
]
ComplianceResultLiteral = Literal["satisfied", "insufficient", "indeterminate"]


@dataclass(frozen=True, slots=True)
class RegisterExternalSummaryInput:
    """施設基準用外部実績サマリーの登録入力。"""

    store_id: str
    target_period_start: date
    target_period_end: date
    source_note: str
    summary_values: tuple[tuple[str, Decimal], ...] = ()


@dataclass(frozen=True, slots=True)
class ExternalSummaryItem:
    """外部実績サマリーの公開読取結果。"""

    id: str
    store_id: str
    target_period_start: date
    target_period_end: date
    source_note: str
    confirmed_at: datetime
    summary_values: tuple[tuple[str, Decimal], ...]


@dataclass(frozen=True, slots=True)
class AssessComplianceInput:
    """適合性評価の実行入力。根拠不足時は indeterminate を明示する。

    ``evidence_refs`` の ``summary:<キー>`` 形式は外部実績サマリーの値を指し、
    対応する値がない場合は根拠不足として扱う。
    """

    store_id: str
    requirement_version_id: str
    standard_code: str | None = None
    assessed_by: str | None = None
    reasons: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()
    external_summary_id: str | None = None
    group_assessment_id: str | None = None
    verified_evidence_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ComplianceAssessmentItem:
    """適合性評価の公開読取結果。"""

    id: str
    store_id: str
    requirement_version_id: str
    result: ComplianceResultLiteral
    assessed_at: datetime
    assessed_by: str
    reasons: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    external_summary_id: str | None
    group_assessment_id: str | None
    verified_evidence_ids: tuple[str, ...]
    effective_for_billing: bool


@dataclass(frozen=True, slots=True)
class DraftNotificationInput:
    """行政届出の下書き入力。"""

    store_id: str
    requirement_version_id: str
    kind: NotificationKindLiteral = "new"
    assessment_id: str | None = None
    evidence_refs: tuple[str, ...] = ()
    applicable_from: date | None = None
    applicable_to: date | None = None


@dataclass(frozen=True, slots=True)
class SubmitNotificationInput:
    """行政届出の提出入力。提出時点の根拠を固定する。"""

    evidence_refs: tuple[str, ...] | None = None
    assessment_id: str | None = None


@dataclass(frozen=True, slots=True)
class NotificationItem:
    """行政届出の公開読取結果。"""

    id: str
    kind: NotificationKindLiteral
    status: NotificationStatusLiteral
    store_id: str
    requirement_version_id: str
    assessment_id: str | None
    evidence_refs: tuple[str, ...]
    applicable_from: date | None
    applicable_to: date | None
    submitted_at: datetime | None
    confirmed_at: datetime | None
    withdrawn_at: datetime | None
    history: tuple[str, ...]
    effective_for_billing: bool


@dataclass(frozen=True, slots=True)
class ListFacilityStandardsQuery:
    """評価・届出履歴の絞込条件。"""

    store_id: str | None = None
    requirement_version_id: str | None = None


class FacilityStandardCommandPort(Protocol):
    """外部実績登録・適合性評価・届出の更新を実行する。"""

    def register_external_summary(
        self,
        data: RegisterExternalSummaryInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> ExternalSummaryItem: ...

    def assess_compliance(
        self,
        data: AssessComplianceInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> ComplianceAssessmentItem: ...

    def draft_notification(
        self,
        data: DraftNotificationInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> NotificationItem: ...

    def submit_notification(
        self,
        notification_id: str,
        data: SubmitNotificationInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> NotificationItem: ...

    def confirm_notification(
        self,
        notification_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> NotificationItem: ...

    def begin_correction(
        self,
        notification_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> NotificationItem: ...

    def withdraw_notification(
        self,
        notification_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> NotificationItem: ...


class FacilityStandardQueryPort(Protocol):
    """外部実績・評価・届出の履歴と適用期間を参照する。"""

    def list_external_summaries(
        self,
        store_id: str,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> tuple[ExternalSummaryItem, ...]: ...

    def list_assessments(
        self,
        query: ListFacilityStandardsQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> tuple[ComplianceAssessmentItem, ...]: ...

    def list_notifications(
        self,
        query: ListFacilityStandardsQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> tuple[NotificationItem, ...]: ...

    def get_notification(
        self,
        notification_id: str,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> NotificationItem: ...


class GroupAssessmentQueryPort(Protocol):
    """同一グループ判定の履歴と4点セットを参照する。"""

    def get_assessment(
        self, assessment_id: str, *, scope_type: str, tenant_id: str | None
    ) -> GroupAssessmentItem: ...

    def list_assessments(
        self,
        query: ListGroupAssessmentsQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
    ) -> tuple[GroupAssessmentItem, ...]: ...

    def get_four_point_set(
        self,
        store_id: str,
        *,
        as_of: date,
        recorded_as_of: datetime | None,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str,
    ) -> FourPointSetView: ...


PeriodicReportKindLiteral = Literal["g_mis", "narcotics_annual", "july_periodic"]
PeriodicReportStatusLiteral = Literal["preparing", "submitted", "accepted", "returned"]
InspectionItemResultLiteral = Literal["compliant", "non_compliant", "not_applicable"]


@dataclass(frozen=True, slots=True)
class DraftPeriodicReportInput:
    """定期行政報告の下書き入力。"""

    store_id: str
    kind: PeriodicReportKindLiteral
    target_period_start: date
    target_period_end: date
    submission_deadline: date
    recipient: str
    submission_copy_refs: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PeriodicReportItem:
    """定期行政報告の公開読取結果。"""

    id: str
    kind: PeriodicReportKindLiteral
    status: PeriodicReportStatusLiteral
    store_id: str
    target_period_start: date
    target_period_end: date
    submission_deadline: date
    recipient: str
    submission_copy_refs: tuple[str, ...]
    submitted_at: datetime | None
    accepted_at: datetime | None
    returned_at: datetime | None
    return_reason: str | None
    history: tuple[str, ...]
    is_accepted: bool


@dataclass(frozen=True, slots=True)
class SubmitPeriodicReportInput:
    """定期行政報告の提出入力。提出控えを固定する。"""

    submission_copy_refs: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class ReturnPeriodicReportInput:
    """定期行政報告の差戻し入力。"""

    return_reason: str


@dataclass(frozen=True, slots=True)
class ListPeriodicReportsQuery:
    """定期行政報告履歴の絞込条件。"""

    store_id: str | None = None
    kind: PeriodicReportKindLiteral | None = None
    status: PeriodicReportStatusLiteral | None = None


@dataclass(frozen=True, slots=True)
class InspectionItemInput:
    """医療安全点検項目の入力。"""

    item_code: str
    item_name: str
    result: InspectionItemResultLiteral
    note: str | None = None


@dataclass(frozen=True, slots=True)
class RecordInspectionInput:
    """医療安全点検結果の記録入力。"""

    store_id: str
    target_period_start: date
    target_period_end: date
    guideline_ref: str
    items: tuple[InspectionItemInput, ...]
    procedure_refs: tuple[str, ...] = ()
    findings: tuple[str, ...] = ()
    inspected_by: str | None = None


@dataclass(frozen=True, slots=True)
class InspectionItemView:
    """医療安全点検項目の公開読取結果。"""

    item_code: str
    item_name: str
    result: InspectionItemResultLiteral
    note: str | None = None


@dataclass(frozen=True, slots=True)
class MedicalSafetyInspectionItemView:
    """医療安全点検記録の公開読取結果。"""

    id: str
    store_id: str
    target_period_start: date
    target_period_end: date
    inspected_at: datetime
    inspected_by: str
    guideline_ref: str
    procedure_refs: tuple[str, ...]
    findings: tuple[str, ...]
    items: tuple[InspectionItemView, ...]
    has_non_compliance: bool


class PeriodicReportCommandPort(Protocol):
    """定期行政報告・医療安全点検の更新を実行する。"""

    def draft_report(
        self,
        data: DraftPeriodicReportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PeriodicReportItem: ...

    def submit_report(
        self,
        report_id: str,
        data: SubmitPeriodicReportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PeriodicReportItem: ...

    def accept_report(
        self,
        report_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PeriodicReportItem: ...

    def return_report(
        self,
        report_id: str,
        data: ReturnPeriodicReportInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PeriodicReportItem: ...

    def record_inspection(
        self,
        data: RecordInspectionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> MedicalSafetyInspectionItemView: ...


class PeriodicReportQueryPort(Protocol):
    """定期行政報告・医療安全点検の履歴を参照する。"""

    def list_reports(
        self,
        query: ListPeriodicReportsQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> tuple[PeriodicReportItem, ...]: ...

    def get_report(
        self,
        report_id: str,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> PeriodicReportItem: ...

    def list_inspections(
        self,
        store_id: str | None,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> tuple[MedicalSafetyInspectionItemView, ...]: ...
