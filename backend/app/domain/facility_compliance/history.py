"""同一グループ判定の追記履歴と4点セット復元の読取モデル。"""

from dataclasses import dataclass
from datetime import date, datetime

from app.domain.corporate.identifiers import CorporationId
from app.domain.facility_compliance.identifiers import GroupAssessmentId
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.facility_compliance.value_objects import GroupAssessmentStatus
from app.domain.foundation.primitives import AwareDatetime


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
