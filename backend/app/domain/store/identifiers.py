"""店舗コンテキストの識別子（EntityId）。"""

from dataclasses import dataclass

from app.domain.foundation.identifiers import EntityId


@dataclass(frozen=True, slots=True)
class StoreId(EntityId):
    """薬局店舗を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class StoreOperatorAssignmentId(EntityId):
    """店舗と開設者の関係履歴を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class OperatorCorporationId(EntityId):
    """店舗コンテキスト側で参照する開設者法人 ID。"""
