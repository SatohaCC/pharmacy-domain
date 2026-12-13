"""法人アクセス管理コンテキストの識別子定義。"""

from dataclasses import dataclass

from app.domain.foundation.identifiers import EntityId


@dataclass(frozen=True, slots=True)
class JobTitleId(EntityId):
    """法人内職種マスタを一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class StoreAdminGrantId(EntityId):
    """店舗管理者権限の付与レコードを一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class OperationPermissionId(EntityId):
    """アカウントへの直接操作権限付与レコードを一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class PermissionAuditLogId(EntityId):
    """権限付与・取消の監査記録を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class AuditLogId(EntityId):
    """包括的監査ログの 1 レコードを一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class AuditReviewRecordId(EntityId):
    """不審アクセス定期レビュー記録を一意に識別する ID。"""


@dataclass(frozen=True, slots=True)
class DelegatedSupportSessionId(EntityId):
    """保守代行セッションを一意に識別する ID。"""
