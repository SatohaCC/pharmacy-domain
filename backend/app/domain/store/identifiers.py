"""店舗コンテキストの識別子（EntityId）。"""

from dataclasses import dataclass

from app.domain.foundation.identifiers import EntityId


@dataclass(frozen=True, slots=True)
class StoreId(EntityId):
    """薬局店舗を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class StoreLocationId(EntityId):
    """店舗の物理拠点を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class StoreBrandAssignmentId(EntityId):
    """店舗への屋号割当を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class FacilityLicenseId(EntityId):
    """店舗の行政許可の一世代を識別する ID。"""


@dataclass(frozen=True, slots=True)
class InsuranceDesignationId(EntityId):
    """保険薬局の指定を一意に識別する ID。"""
