"""法人コンテキストが所有する識別子。"""

from dataclasses import dataclass

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.identifiers import EntityId

_MAX_ID_LENGTH = 128


@dataclass(frozen=True, slots=True)
class CorporationId(EntityId):
    """法人（個人開設者を含む）を一意に識別する ID。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > _MAX_ID_LENGTH:
            raise DomainValidationError(
                f"法人 ID は {_MAX_ID_LENGTH} 文字以内で指定してください。",
                details={"field": "corporation_id"},
            )


@dataclass(frozen=True, slots=True)
class DataSuccessionId(EntityId):
    """データ承継を一意に識別する ID。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > _MAX_ID_LENGTH:
            raise DomainValidationError(
                f"データ承継 ID は {_MAX_ID_LENGTH} 文字以内で指定してください。",
                details={"field": "data_succession_id"},
            )


@dataclass(frozen=True, slots=True)
class CorporateRelationId(EntityId):
    """法人間関係を一意に識別する ID。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > _MAX_ID_LENGTH:
            raise DomainValidationError(
                f"法人間関係 ID は {_MAX_ID_LENGTH} 文字以内で指定してください。",
                details={"field": "relation_id"},
            )


@dataclass(frozen=True, slots=True)
class ReimbursementMasterRolloutId(EntityId):
    """算定用マスタ配信版を一意に識別する ID（`reimbursement_master.py` から逐語移設）。"""


@dataclass(frozen=True, slots=True)
class StoreMasterApplicationId(EntityId):
    """店舗別適用記録を一意に識別する ID（`reimbursement_master.py` から逐語移設）。"""


@dataclass(frozen=True, slots=True)
class RetentionExportId(EntityId):
    """法定保存出力（1 回の出力手続）を一意に識別する ID（`retention_export.py` から逐語移設）。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > _MAX_ID_LENGTH:
            raise DomainValidationError(
                f"法定保存出力 ID は {_MAX_ID_LENGTH} 文字以内で指定してください。",
                details={"field": "retention_export_id"},
            )
