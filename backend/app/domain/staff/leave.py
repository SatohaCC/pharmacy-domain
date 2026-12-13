"""スタッフの休業と復職の記録。"""

from dataclasses import dataclass, replace
from datetime import date, datetime
from enum import StrEnum

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.identifiers import StaffId, StaffLeaveId
from app.domain.store.identifiers import StoreId


class LeaveCategory(StrEnum):
    """休業の区分（産前産後・育児・介護）。"""

    MATERNITY = "maternity"
    CHILDCARE = "childcare"
    CAREGIVING = "caregiving"


def _validate_date(value: date, *, field: str) -> None:
    """datetime（date のサブクラス）を除外し、純粋な date 型であることを検証する。"""
    if not isinstance(value, date) or isinstance(value, datetime):
        raise DomainValidationError(
            "休業日は日付で指定してください。",
            details={"field": field},
        )


@dataclass(frozen=True, slots=True)
class CombinedStoreTenure:
    """店舗別の合算在籍期間と算定根拠。

    休業前日数と復職後日数は呼び出し側（配属履歴の集計）が確定させ、
    休業記録側は合算可否と根拠文の組み立てを受け持つ。
    """

    store_id: StoreId
    pre_leave_days: int
    post_return_days: int
    combined_days: int
    carried_over: bool
    basis: str


def _require_tenure_days(value: int, *, field: str) -> None:
    """在籍日数が0以上の整数であることを検証する。"""
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise DomainValidationError(
            "在籍期間の日数は0以上の整数で指定してください。",
            details={"field": field},
        )


def _tenure_basis_text(
    *,
    carried_over: bool,
    returned: bool,
    pre_leave_days: int,
    post_return_days: int,
    combined_days: int,
) -> str:
    """合算可否に応じた算定根拠文を組み立てる。"""
    if not returned:
        return (
            "復職が未登録のため合算を確定しない。"
            f"休業前{pre_leave_days}日と復職後{post_return_days}日は合算しない。"
        )
    if carried_over:
        return (
            "同一店舗へ復職したため休業前後の在籍期間を合算する。"
            f"休業前{pre_leave_days}日と復職後{post_return_days}日を合算し{combined_days}日とする。"
        )
    return (
        "別店舗への復職または対象外店舗のため合算しない。"
        f"休業前{pre_leave_days}日は含めず復職後{post_return_days}日を{combined_days}日とする。"
    )


@dataclass(frozen=True, slots=True)
class StaffLeaveRecord:
    """スタッフ一人の休業と復職を保持する記録。

    休業期間は ``start_date`` から終了日までを両端を含む期間として扱う。
    終了日は、復職済みの記録では復職日とし、復職前の記録では休業終了日とする。
    休業終了日も復職日も未定の場合は、期間は未終了（継続中）として扱う。
    """

    id: StaffLeaveId
    staff_id: StaffId
    category: LeaveCategory
    store_id: StoreId
    start_date: date
    end_date: date | None = None
    return_date: date | None = None
    return_store_id: StoreId | None = None
    recorded_at: AwareDatetime | None = None

    def __post_init__(self) -> None:
        _validate_date(self.start_date, field="start_date")
        if self.end_date is not None:
            _validate_date(self.end_date, field="end_date")
            if self.end_date < self.start_date:
                raise DomainValidationError(
                    "休業終了日は休業開始日以降の日付である必要があります。",
                    details={"field": "end_date"},
                )
        if self.return_date is not None:
            _validate_date(self.return_date, field="return_date")
            if self.return_date < self.start_date:
                raise DomainValidationError(
                    "復職日は休業開始日以降の日付である必要があります。",
                    details={"field": "return_date"},
                )
        if (self.return_date is None) != (self.return_store_id is None):
            raise DomainValidationError(
                "復職日と復職先店舗は合わせて指定してください。",
                details={"field": "return_date"},
            )

    @property
    def effective_end_date(self) -> date | None:
        """期間判定で使う終了日を返す（未定なら ``None``）。"""
        if self.return_date is not None:
            return self.return_date
        return self.end_date

    @property
    def is_same_store_return(self) -> bool:
        """休業前の店舗と同一店舗への復職であるかを返す。"""
        return self.return_store_id is not None and self.return_store_id == self.store_id

    def record_return(self, return_date: date, return_store_id: StoreId) -> StaffLeaveRecord:
        """復職日と復職先店舗を記録した新しい記録を返す。"""
        if self.return_date is not None:
            raise DomainValidationError(
                "復職日はすでに記録されています。",
                details={"field": "return_date"},
            )
        return replace(self, return_date=return_date, return_store_id=return_store_id)

    def overlaps(self, other: StaffLeaveRecord) -> bool:
        """他の休業記録と期間が重なるかを判定する（両端を含むため境界日も重なる）。"""
        self_end = self.effective_end_date or date.max
        other_end = other.effective_end_date or date.max
        return self.start_date <= other_end and other.start_date <= self_end

    def conflicts_with(self, other: StaffLeaveRecord) -> bool:
        """同じスタッフの別の休業記録と期間が重なるかを判定する。"""
        return self.id != other.id and self.staff_id == other.staff_id and self.overlaps(other)

    def carries_over_tenure_to(self, store_id: StoreId) -> bool:
        """同一店舗への復職として店舗在籍期間の合算対象になるかを判定する。"""
        return self.is_same_store_return and store_id == self.store_id


def assess_store_tenure(
    records: tuple[StaffLeaveRecord, ...],
    store_id: StoreId,
    pre_leave_days: int,
    post_return_days: int,
) -> CombinedStoreTenure:
    """指定店舗の合算在籍期間を休業記録群から算定する。

    後続の要件評価（かかりつけ薬剤師等）が参照する店舗別の合算根拠を返す。
    同一店舗復職の記録が一つでもあれば休業前後を合算し、
    なければ復職後のみを在籍期間とする。
    """
    _require_tenure_days(pre_leave_days, field="pre_leave_days")
    _require_tenure_days(post_return_days, field="post_return_days")
    carried = any(record.carries_over_tenure_to(store_id) for record in records)
    returned = any(record.return_date is not None for record in records)
    combined = pre_leave_days + post_return_days if carried else post_return_days
    return CombinedStoreTenure(
        store_id=store_id,
        pre_leave_days=pre_leave_days,
        post_return_days=post_return_days,
        combined_days=combined,
        carried_over=carried,
        basis=_tenure_basis_text(
            carried_over=carried,
            returned=returned,
            pre_leave_days=pre_leave_days,
            post_return_days=post_return_days,
            combined_days=combined,
        ),
    )
