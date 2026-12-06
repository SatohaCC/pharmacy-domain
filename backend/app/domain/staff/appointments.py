"""店舗における管理薬剤師の就任。"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.identifiers import StaffId
from app.domain.store.identifiers import StoreId


class DeclarationState(StrEnum):
    """他法人での兼務に関する申告・確認の状態。"""

    UNREPORTED = "unreported"
    DECLARED = "declared"
    CONFIRMED = "confirmed"


@dataclass(frozen=True, slots=True)
class StaffAppointment:
    """許可の世代をまたいで、同じ店舗への就任を保持する。"""

    id: str
    staff_id: StaffId
    store_id: StoreId
    period: EffectiveDateRange
    tenure: EffectiveDateRange
    weekly_hours: Decimal
    declaration: DeclarationState
    recorded_at: AwareDatetime

    def __post_init__(self) -> None:
        if not self.weekly_hours.is_finite() or self.weekly_hours < 0 or self.weekly_hours > 168:
            raise DomainValidationError(
                "週勤務時間は0時間以上168時間以下で指定してください。",
                details={"field": "weekly_hours"},
            )
        if not self.tenure.contains(self.period.valid_from) or (
            self.tenure.valid_to is not None
            and (self.period.valid_to is None or self.period.valid_to > self.tenure.valid_to)
        ):
            raise DomainValidationError(
                "就任期間は在籍期間内で指定してください。",
                details={"field": "valid_from"},
            )

    def conflicts_with(self, other: StaffAppointment) -> bool:
        """同じスタッフの別店舗への兼務に該当するかを判定する。"""
        return (
            self.staff_id == other.staff_id
            and self.store_id != other.store_id
            and self.period.overlaps(other.period)
        )

    def conflicts_on_store(self, other: StaffAppointment) -> bool:
        """同じ店舗での重複就任（1店舗1名専任違反）に該当するかを判定する。"""
        return (
            self.id != other.id
            and self.store_id == other.store_id
            and self.period.overlaps(other.period)
        )
