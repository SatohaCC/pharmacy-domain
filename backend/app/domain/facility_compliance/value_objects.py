"""報酬算定上の同一グループ判定の状態と根拠スナップショット。"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from app.domain.corporate.identifiers import CorporateRelationId, CorporationId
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
