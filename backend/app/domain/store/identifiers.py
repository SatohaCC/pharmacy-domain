"""店舗コンテキストの識別子（EntityId）。"""

from dataclasses import dataclass

from app.domain.foundation.identifiers import EntityId


@dataclass(frozen=True, slots=True)
class StoreId(EntityId):
    """薬局店舗を一意に識別する ID。"""
