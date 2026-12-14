"""店舗コンテキストの識別子（EntityId）。"""

from dataclasses import dataclass

from app.domain.foundation.identifiers import EntityId


@dataclass(frozen=True, slots=True)
class StoreId(EntityId):
    """薬局店舗を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class PublicProgramDesignationId(EntityId):
    """公費負担医療・労災・介護保険等の指定を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class PharmacyRecognitionId(EntityId):
    """薬局認定（地域連携薬局等）を一意に識別する ID。"""
