"""報酬算定上の同一グループ判定の集約。"""

from dataclasses import dataclass, replace
from datetime import date
from typing import Self

from app.domain.corporate.identifiers import CorporationId
from app.domain.facility_compliance.exceptions import InvalidGroupAssessmentError
from app.domain.facility_compliance.identifiers import GroupAssessmentId
from app.domain.facility_compliance.primitives import ReimbursementRegimeVersion
from app.domain.facility_compliance.services import resolve_same_group_with_evidences
from app.domain.facility_compliance.value_objects import (
    CorporateRelationEvidence,
    GroupAssessmentStatus,
)
from app.domain.foundation.primitives import AwareDatetime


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
