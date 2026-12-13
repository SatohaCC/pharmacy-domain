"""施設基準・届出コンテキストが所有する識別子。"""

from dataclasses import dataclass

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.identifiers import EntityId

_MAX_ID_LENGTH = 128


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
