"""スタッフの所属契約と店舗配属の期間を管理する。"""

from dataclasses import dataclass, replace
from datetime import date

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime, NonEmptyString
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.identifiers import StaffId
from app.domain.store.identifiers import StoreId

STANDARD_EMPLOYMENT_CATEGORIES: tuple[str, ...] = (
    "full_time",
    "part_time",
    "dispatch",
    "outsourced",
    "intern",
)
ASSIGNMENT_CATEGORIES: tuple[str, ...] = ("regular", "support", "intern", "other")


class StaffRelationLabel(NonEmptyString):
    """所属区分・配属区分・担当役割に使う業務ラベル。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable():
            raise DomainValidationError("区分や役割に制御文字は使用できません。")


@dataclass(frozen=True, slots=True)
class StaffRelation:
    """一つの所属契約または配属の有効期間と内容。"""

    id: str
    staff_id: StaffId
    category: StaffRelationLabel
    period: EffectiveDateRange
    recorded_at: AwareDatetime
    store_id: StoreId | None = None
    role: StaffRelationLabel | None = None

    def __post_init__(self) -> None:
        if (self.store_id is None) != (self.role is None):
            raise DomainValidationError("配属には店舗と担当役割が必要です。")
        if self.store_id is not None and self.category.value in {"主配属", "副配属", "主", "副"}:
            raise DomainValidationError(
                "店舗配属に主・副の区分はありません。", details={"field": "category"}
            )

    def end(self, end_date: date, recorded_at: AwareDatetime) -> StaffRelation:
        """過去の改訂を保ったまま有効期間を終了する。"""
        return replace(self, period=self.period.close_at(end_date), recorded_at=recorded_at)
