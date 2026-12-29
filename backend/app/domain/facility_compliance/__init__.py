"""施設基準・届出コンテキストのドメイン層パッケージ。"""

from app.domain.facility_compliance.entities import GroupAssessment
from app.domain.facility_compliance.exceptions import (
    FacilityComplianceError,
    GroupAssessmentNotFoundError,
    InvalidFacilityStandardError,
    InvalidGroupAssessmentError,
    InvalidPeriodicReportError,
)
from app.domain.facility_compliance.history import DispensingPointInTime, GroupAssessmentRecord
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
    MedicalSafetyInspectionItem,
    MedicalSafetyInspectionItemResult,
    PeriodicRegulatoryReport,
    PeriodicReportKind,
    PeriodicReportStatus,
)
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.facility_compliance.repositories import (
    DispensingPointQuery,
    GroupAssessmentRepository,
)
from app.domain.facility_compliance.services import resolve_same_group
from app.domain.facility_compliance.standards import (
    AddOnBillingDecision,
    ComplianceAssessment,
    ComplianceResult,
    EvidenceReferenceSnapshot,
    ExternalPerformanceSummary,
    FacilityStandardNotification,
    FacilityStandardNotificationKind,
    FacilityStandardNotificationStatus,
    FacilityStandardRequirementVersion,
    SpecialDispensingBasicCategory,
    TargetAddOn,
    evaluate_r8_special_basic_add_on_linkage,
    evaluate_r8_special_basic_linkages,
)
from app.domain.facility_compliance.value_objects import (
    CorporateRelationEvidence,
    GroupAssessmentStatus,
    GroupRelationKind,
)

__all__ = [
    "AddOnBillingDecision",
    "ComplianceAssessment",
    "ComplianceAssessmentId",
    "ComplianceResult",
    "CorporateRelationEvidence",
    "DispensingPointInTime",
    "DispensingPointQuery",
    "EvidenceReferenceSnapshot",
    "ExternalPerformanceSummary",
    "ExternalPerformanceSummaryId",
    "FacilityComplianceError",
    "FacilityStandardNotification",
    "FacilityStandardNotificationId",
    "FacilityStandardNotificationKind",
    "FacilityStandardNotificationStatus",
    "FacilityStandardRequirementVersion",
    "FacilityStandardRequirementVersionId",
    "GroupAssessment",
    "GroupAssessmentId",
    "GroupAssessmentNotFoundError",
    "GroupAssessmentRecord",
    "GroupAssessmentRepository",
    "GroupAssessmentStatus",
    "GroupRelationKind",
    "InvalidFacilityStandardError",
    "InvalidGroupAssessmentError",
    "InvalidPeriodicReportError",
    "MedicalSafetyInspection",
    "MedicalSafetyInspectionId",
    "MedicalSafetyInspectionItem",
    "MedicalSafetyInspectionItemResult",
    "PeriodicRegulatoryReport",
    "PeriodicRegulatoryReportId",
    "PeriodicReportKind",
    "PeriodicReportStatus",
    "ReimbursementRegimeVersion",
    "SpecialDispensingBasicCategory",
    "TargetAddOn",
    "evaluate_r8_special_basic_add_on_linkage",
    "evaluate_r8_special_basic_linkages",
    "resolve_same_group",
]
