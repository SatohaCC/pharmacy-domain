"""施設基準・届出コンテキストが所有する識別子。"""

from dataclasses import dataclass

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.identifiers import EntityId

_MAX_ID_LENGTH = 128


def _validate_facility_standard_id(value: str, *, label: str, field: str) -> None:
    if len(value) > _MAX_ID_LENGTH:
        raise DomainValidationError(
            f"{label}は {_MAX_ID_LENGTH} 文字以内で指定してください。",
            details={"field": field},
        )


@dataclass(frozen=True, slots=True)
class FacilityStandardRequirementVersionId(EntityId):
    """施設基準要件の版を一意に識別する ID。"""

    def validate(self) -> None:
        super().validate()
        _validate_facility_standard_id(
            self.value,
            label="施設基準要件版 ID",
            field="facility_standard_requirement_version_id",
        )


@dataclass(frozen=True, slots=True)
class ExternalPerformanceSummaryId(EntityId):
    """施設基準用外部実績サマリーを一意に識別する ID。"""

    def validate(self) -> None:
        super().validate()
        _validate_facility_standard_id(
            self.value,
            label="外部実績サマリー ID",
            field="external_performance_summary_id",
        )


@dataclass(frozen=True, slots=True)
class ComplianceAssessmentId(EntityId):
    """店舗ごとの施設基準適合性評価を一意に識別する ID。"""

    def validate(self) -> None:
        super().validate()
        _validate_facility_standard_id(
            self.value,
            label="適合性評価 ID",
            field="compliance_assessment_id",
        )


@dataclass(frozen=True, slots=True)
class FacilityStandardNotificationId(EntityId):
    """施設基準の行政届出を一意に識別する ID。"""

    def validate(self) -> None:
        super().validate()
        _validate_facility_standard_id(
            self.value,
            label="施設基準届出 ID",
            field="facility_standard_notification_id",
        )


@dataclass(frozen=True, slots=True)
class PeriodicRegulatoryReportId(EntityId):
    """定期行政報告を一意に識別する ID。"""

    def validate(self) -> None:
        super().validate()
        _validate_facility_standard_id(
            self.value,
            label="定期行政報告 ID",
            field="periodic_regulatory_report_id",
        )


@dataclass(frozen=True, slots=True)
class MedicalSafetyInspectionId(EntityId):
    """医療安全点検記録を一意に識別する ID。"""

    def validate(self) -> None:
        super().validate()
        _validate_facility_standard_id(
            self.value,
            label="医療安全点検 ID",
            field="medical_safety_inspection_id",
        )


@dataclass(frozen=True, slots=True)
class GroupAssessmentId(EntityId):
    """報酬算定上の同一グループ判定を一意に識別する ID。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > _MAX_ID_LENGTH:
            raise DomainValidationError(
                f"同一グループ判定 ID は {_MAX_ID_LENGTH} 文字以内で指定してください。",
                details={"field": "group_assessment_id"},
            )
