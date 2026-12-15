"""同一グループ判定・施設基準届出の保存・参照ポート。"""

from datetime import date
from typing import Protocol

from app.domain.corporate.identifiers import CorporationId
from app.domain.facility_compliance.entities import GroupAssessment
from app.domain.facility_compliance.history import DispensingPointInTime
from app.domain.facility_compliance.identifiers import (
    ComplianceAssessmentId,
    ExternalPerformanceSummaryId,
    FacilityStandardNotificationId,
    FacilityStandardRequirementVersionId,
    GroupAssessmentId,
    MedicalSafetyInspectionId,
    PeriodicRegulatoryReportId,
)
from app.domain.facility_compliance.periodic import (
    MedicalSafetyInspection,
    PeriodicRegulatoryReport,
    PeriodicReportKind,
    PeriodicReportStatus,
)
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.facility_compliance.standards import (
    ComplianceAssessment,
    ExternalPerformanceSummary,
    FacilityStandardNotification,
    FacilityStandardRequirementVersion,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId


class GroupAssessmentRepository(Protocol):
    """判定の追記と取得を担う。"""

    def add(
        self, assessment: GroupAssessment, *, recorded_by: str | None, evidence: str | None
    ) -> None: ...

    def get(self, assessment_id: GroupAssessmentId) -> GroupAssessment | None: ...

    def list_history(
        self,
        *,
        regime_version: ReimbursementRegimeVersion | None = None,
        basis_date: date | None = None,
        corporation_id: CorporationId | None = None,
    ) -> tuple[GroupAssessment, ...]: ...


class DispensingPointQuery(Protocol):
    """調剤実施日時点の4点セットを復元する。"""

    def get_four_point_set(
        self,
        store_id: str,
        *,
        as_of: date,
        recorded_as_of: AwareDatetime | None,
    ) -> DispensingPointInTime | None: ...


class FacilityStandardRequirementVersionRepository(Protocol):
    """要件版の登録・取得を担う。"""

    def add_version(self, version: FacilityStandardRequirementVersion) -> None: ...

    def get_version(
        self, version_id: FacilityStandardRequirementVersionId
    ) -> FacilityStandardRequirementVersion | None: ...


class ExternalPerformanceSummaryRepository(Protocol):
    """外部実績サマリーの登録・取得を担う。"""

    def add_summary(self, summary: ExternalPerformanceSummary) -> None: ...

    def get_summary(
        self, summary_id: ExternalPerformanceSummaryId
    ) -> ExternalPerformanceSummary | None: ...

    def list_summaries_for_store(
        self, store_id: StoreId
    ) -> tuple[ExternalPerformanceSummary, ...]: ...


class ComplianceAssessmentRepository(Protocol):
    """適合性評価の追記・取得を担う。"""

    def add_assessment(self, assessment: ComplianceAssessment) -> None: ...

    def get_assessment(
        self, assessment_id: ComplianceAssessmentId
    ) -> ComplianceAssessment | None: ...

    def list_assessments(
        self,
        *,
        store_id: StoreId | None = None,
        requirement_version_id: FacilityStandardRequirementVersionId | None = None,
    ) -> tuple[ComplianceAssessment, ...]: ...


class FacilityStandardNotificationRepository(Protocol):
    """行政届出の改訂追記・最新取得を担う。提出済み内容の暗黙変更は行わない。"""

    def append_notification(
        self,
        notification: FacilityStandardNotification,
        *,
        recorded_at: AwareDatetime,
        recorded_by: str,
    ) -> None: ...

    def get_notification(
        self, notification_id: FacilityStandardNotificationId
    ) -> FacilityStandardNotification | None: ...

    def list_notifications(
        self,
        *,
        store_id: StoreId | None = None,
        requirement_version_id: FacilityStandardRequirementVersionId | None = None,
    ) -> tuple[FacilityStandardNotification, ...]: ...


class PeriodicRegulatoryReportRepository(Protocol):
    """定期行政報告の改訂追記・最新取得を担う。提出控えの暗黙変更は行わない。"""

    def append_report(
        self, report: PeriodicRegulatoryReport, *, recorded_at: AwareDatetime, recorded_by: str
    ) -> None: ...

    def get_report(
        self, report_id: PeriodicRegulatoryReportId
    ) -> PeriodicRegulatoryReport | None: ...

    def list_reports(
        self,
        *,
        store_id: StoreId | None = None,
        kind: PeriodicReportKind | None = None,
        status: PeriodicReportStatus | None = None,
    ) -> tuple[PeriodicRegulatoryReport, ...]: ...


class MedicalSafetyInspectionRepository(Protocol):
    """医療安全点検記録の追記・取得を担う。"""

    def add_inspection(self, inspection: MedicalSafetyInspection) -> None: ...

    def get_inspection(
        self, inspection_id: MedicalSafetyInspectionId
    ) -> MedicalSafetyInspection | None: ...

    def list_inspections(
        self,
        *,
        store_id: StoreId | None = None,
    ) -> tuple[MedicalSafetyInspection, ...]: ...
