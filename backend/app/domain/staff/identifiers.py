"""スタッフの公開識別子。"""

from app.domain.foundation.identifiers import EntityId


class StaffId(EntityId):
    """法人テナント内のスタッフを識別する。"""


class StaffLeaveId(EntityId):
    """スタッフの休業記録を識別する。"""


class FamilyPharmacistAssessmentId(EntityId):
    """かかりつけ薬剤師要件評価を識別する。"""


class PharmacistRegulatoryNoticeId(EntityId):
    """薬剤師異動に伴う行政届出を識別する。"""
