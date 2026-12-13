"""同一グループ判定の保存・参照ポート。"""

from datetime import date
from typing import Protocol

from app.domain.corporate.identifiers import CorporationId
from app.domain.facility_compliance.entities import GroupAssessment
from app.domain.facility_compliance.history import DispensingPointInTime
from app.domain.facility_compliance.identifiers import GroupAssessmentId
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.foundation.primitives import AwareDatetime


class GroupAssessmentRepository(Protocol):
    """判定の追記と取得を担う。"""

    def add(self, assessment: GroupAssessment, *, recorded_by: str | None) -> None: ...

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
