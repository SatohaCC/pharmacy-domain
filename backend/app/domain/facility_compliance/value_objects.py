"""報酬算定上の同一グループ判定の状態と根拠スナップショット。"""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from fractions import Fraction

from app.domain.corporate.identifiers import CorporateRelationId, CorporationId
from app.domain.facility_compliance.exceptions import (
    InvalidFacilityStandardError,
    InvalidPeriodicReportError,
)
from app.domain.facility_compliance.identifiers import GroupAssessmentId
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.foundation.primitives import AwareDatetime


class GroupAssessmentStatus(StrEnum):
    """同一グループ判定の確定状態。"""

    DRAFT = "draft"
    CONFIRMED = "confirmed"


class GroupRelationKind(StrEnum):
    """同一グループ判定で固定する法人間関係の種別。法人間関係の種別と値集合を共有する。"""

    PARENT_CHILD = "parent_child"
    AFFILIATE = "affiliate"
    FC_VC = "fc_vc"


@dataclass(frozen=True, slots=True)
class CorporateRelationEvidence:
    """判定根拠として固定する法人間関係のスナップショット。"""

    relation_id: CorporateRelationId
    source_corporation_id: CorporationId
    target_corporation_id: CorporationId
    relation_type: GroupRelationKind
    valid_from: date
    valid_to: date | None
    recorded_at: AwareDatetime

    def is_effective_on(self, basis_date: date) -> bool:
        """基準日が関係の適用期間に含まれるかを返す。"""
        return self.valid_from <= basis_date and (
            self.valid_to is None or basis_date < self.valid_to
        )


def _require_non_blank_report(value: str, *, label: str, field_name: str) -> str:
    """定期行政報告・医療安全点検の文字列を検証する（`periodic.py` から逐語移設）。"""
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise InvalidPeriodicReportError(
            f"{label}は空白を含まない文字列で指定してください。",
            details={"field": field_name},
        )
    if len(value) > 512:
        raise InvalidPeriodicReportError(
            f"{label}は 512 文字以内で指定してください。",
            details={"field": field_name},
        )
    return value


class PeriodicReportKind(StrEnum):
    """定期行政報告の種別。"""

    G_MIS = "g_mis"
    NARCOTICS_ANNUAL = "narcotics_annual"
    JULY_PERIODIC = "july_periodic"


class PeriodicReportStatus(StrEnum):
    """定期行政報告の状態。preparing → submitted → accepted が基本遷移である。"""

    PREPARING = "preparing"
    SUBMITTED = "submitted"
    ACCEPTED = "accepted"
    RETURNED = "returned"


class MedicalSafetyInspectionItemResult(StrEnum):
    """医療安全点検の項目ごとの点検結果。"""

    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True, slots=True)
class MedicalSafetyInspectionItem:
    """医療安全管理指針・手順書に対応する点検項目と結果。"""

    item_code: str
    item_name: str
    result: MedicalSafetyInspectionItemResult
    note: str | None = None

    def __post_init__(self) -> None:
        _require_non_blank_report(self.item_code, label="点検項目コード", field_name="item_code")
        _require_non_blank_report(self.item_name, label="点検項目名", field_name="item_name")
        if self.note is not None:
            _require_non_blank_report(self.note, label="点検メモ", field_name="note")


class ComplianceResult(StrEnum):
    """要件×店舗×版ごとの適合性判定結果。"""

    SATISFIED = "satisfied"
    INSUFFICIENT = "insufficient"
    INDETERMINATE = "indeterminate"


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


@dataclass(frozen=True, slots=True)
class GroupAssessmentRecord:
    """追記順に保持する判定レコードの読取表現。"""

    id: GroupAssessmentId
    regime_version: ReimbursementRegimeVersion
    basis_date: date
    targets: frozenset[CorporationId]
    members: frozenset[CorporationId]
    status: GroupAssessmentStatus
    created_at: object
    confirmed_at: object | None = None
    confirmed_by: str | None = None


@dataclass(frozen=True, slots=True)
class EvidenceReferenceSnapshot:
    """評価・提出時点で固定する根拠データへの参照スナップショット。"""

    source_ref: str
    captured_at: AwareDatetime


@dataclass(frozen=True, slots=True)
class DispensingPointInTime:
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
