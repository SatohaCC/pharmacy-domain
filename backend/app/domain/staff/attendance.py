"""勤務予定、勤務実績とその時間区間。"""

import itertools
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.identifiers import StaffId
from app.domain.store.identifiers import StoreId


class WorkKind(StrEnum):
    """予定と実績を区別する。"""

    PLANNED = "planned"
    ACTUAL = "actual"


@dataclass(frozen=True, slots=True)
class WorkSpan:
    """勤務または休憩を半開時間区間で表す。"""

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        try:
            start = AwareDatetime(self.start).value.astimezone(UTC)
            end = AwareDatetime(self.end).value.astimezone(UTC)
        except OverflowError as exc:
            raise DomainValidationError("UTC で表現できる日時を指定してください。") from exc
        if start >= end:
            raise DomainValidationError("終了日時は開始日時より後である必要があります。")
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)

    def overlaps(self, other: WorkSpan) -> bool:
        """区間に共通する時間があるかを判定する。"""
        return self.start < other.end and other.start < self.end


@dataclass(frozen=True, slots=True)
class WorkRecord:
    """一つの勤務予定・実績の改訂。"""

    id: str
    staff_id: StaffId
    store_id: StoreId
    kind: WorkKind
    span: WorkSpan
    breaks: tuple[WorkSpan, ...]
    confirmed: bool
    recorded_at: AwareDatetime

    def __post_init__(self) -> None:
        if self.kind == WorkKind.PLANNED and self.confirmed:
            raise DomainValidationError("勤務予定を実績として確認することはできません。")
        ordered = tuple(sorted(self.breaks, key=lambda span: span.start))
        if any(item.start < self.span.start or item.end > self.span.end for item in ordered):
            raise DomainValidationError("休憩は勤務時間内で指定してください。")
        if any(a.overlaps(b) for a, b in itertools.pairwise(ordered)):
            raise DomainValidationError("休憩時間が重複しています。")
        object.__setattr__(self, "breaks", ordered)
