"""薬歴拡張仕様（追記・訂正、イベント間関連、フォローアップ記録）の識別子。"""

from dataclasses import dataclass

from app.domain.foundation.identifiers import EntityId


@dataclass(frozen=True, slots=True)
class MedicationRevisionId(EntityId):
    """確定済み薬歴への追記・訂正履歴を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class CareEventLinkId(EntityId):
    """イベント間関連を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class FollowUpRecordId(EntityId):
    """フォローアップ実施記録を一意に識別する ID。"""
