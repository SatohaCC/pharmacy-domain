"""スタッフ届出の保存・参照ポート。"""

from typing import Protocol

from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.entities import PharmacistRegulatoryNotice
from app.domain.staff.identifiers import PharmacistRegulatoryNoticeId, StaffId
from app.domain.staff.value_objects import (
    PharmacistMovementKind,
    PharmacistNoticeRecipientKind,
    PharmacistNoticeStatus,
)
from app.domain.store.identifiers import StoreId


class PharmacistRegulatoryNoticeRepository(Protocol):
    """薬剤師異動届出の改訂追記・最新取得を担う。提出控えの暗黙変更は行わない。"""

    def append_notice(
        self,
        notice: PharmacistRegulatoryNotice,
        *,
        recorded_at: AwareDatetime,
        recorded_by: str,
    ) -> None: ...

    def get_notice(
        self, notice_id: PharmacistRegulatoryNoticeId
    ) -> PharmacistRegulatoryNotice | None: ...

    def list_notices(
        self,
        *,
        store_id: StoreId | None = None,
        staff_id: StaffId | None = None,
        movement_kind: PharmacistMovementKind | None = None,
        recipient_kind: PharmacistNoticeRecipientKind | None = None,
        status: PharmacistNoticeStatus | None = None,
    ) -> tuple[PharmacistRegulatoryNotice, ...]: ...
