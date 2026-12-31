"""薬歴コンテキストの公開識別子（EntityId）。"""

from dataclasses import dataclass

from app.domain.foundation.identifiers import EntityId


@dataclass(frozen=True, slots=True)
class CarePatientId(EntityId):
    """患者情報を法人内で参照するための ID。"""


@dataclass(frozen=True, slots=True)
class CareEventId(EntityId):
    """薬歴記載が属するイベント ID。"""


@dataclass(frozen=True, slots=True)
class MedicationRevisionId(EntityId):
    """確定済み薬歴への追記・訂正履歴を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class CareEventLinkId(EntityId):
    """イベント間関連を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class FollowUpRecordId(EntityId):
    """フォローアップ実施記録を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class LabResultId(EntityId):
    """検査値の追記行 1 件を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class LabResultSeriesId(EntityId):
    """初回登録と後続訂正を束ねる検査値シリーズ ID。"""


@dataclass(frozen=True, slots=True)
class PrescriptionAuditId(EntityId):
    """処方監査記録 1 件を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class PrescriptionInquiryId(EntityId):
    """処方監査に連動する疑義照会記録 1 件を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class RemainingMedicationStatusId(EntityId):
    """残薬確認記録 1 件を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class NsipsImportFileId(EntityId):
    """NSIPS 取込台帳レコード 1 件を一意に識別する ID。"""
