"""スタッフの休業・復職記録の期間と店舗在籍期間合算。"""

from dataclasses import replace
from datetime import date

import pytest

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.staff.entities import StaffLeaveRecord
from app.domain.staff.identifiers import StaffId, StaffLeaveId
from app.domain.staff.value_objects import LeaveCategory
from app.domain.store.identifiers import StoreId


def _leave(
    *,
    leave_id: str = "leave-1",
    staff_id: str = "staff-1",
    category: LeaveCategory = LeaveCategory.CHILDCARE,
    store_id: str = "store-a",
    start_date: date = date(2025, 4, 1),
    end_date: date | None = date(2025, 9, 30),
    return_date: date | None = None,
    return_store_id: StoreId | None = None,
) -> StaffLeaveRecord:
    return StaffLeaveRecord(
        id=StaffLeaveId(leave_id),
        staff_id=StaffId(staff_id),
        category=category,
        store_id=StoreId(store_id),
        start_date=start_date,
        end_date=end_date,
        return_date=return_date,
        return_store_id=return_store_id,
    )


@pytest.mark.parametrize(
    "category",
    [LeaveCategory.MATERNITY, LeaveCategory.CHILDCARE, LeaveCategory.CAREGIVING],
)
def test_leave_categories_are_maternity_childcare_and_caregiving(category: LeaveCategory) -> None:
    # Arrange / Act
    record = _leave(category=category)

    # Assert
    assert record.category is category


def test_overlapping_leave_for_same_staff_conflicts() -> None:
    # Arrange
    initial = _leave()
    overlapping = _leave(leave_id="leave-2", start_date=date(2025, 9, 30))
    next_day = _leave(
        leave_id="leave-3",
        start_date=date(2025, 10, 1),
        end_date=date(2025, 12, 31),
    )
    other_staff = _leave(leave_id="leave-4", staff_id="staff-2")

    # Act / Assert
    assert initial.conflicts_with(overlapping)
    assert initial.overlaps(overlapping)
    assert not initial.conflicts_with(next_day)
    assert not initial.conflicts_with(other_staff)
    assert not initial.conflicts_with(replace(initial, id=StaffLeaveId("leave-1")))


def test_open_ended_leave_overlaps_any_later_leave() -> None:
    # Arrange
    ongoing = _leave(end_date=None)
    later = _leave(leave_id="leave-2", start_date=date(2026, 1, 1), end_date=date(2026, 3, 31))

    # Act / Assert
    point = _leave(leave_id="leave-3", start_date=date(2026, 2, 1), end_date=date(2026, 2, 1))
    assert ongoing.conflicts_with(later)
    assert ongoing.overlaps(later)
    assert ongoing.overlaps(point)


def test_leave_start_after_end_is_rejected() -> None:
    # Arrange / Act / Assert
    with pytest.raises(DomainValidationError, match="休業終了日は休業開始日以降"):
        _leave(start_date=date(2025, 5, 1), end_date=date(2025, 4, 30))


def test_leave_start_equal_to_end_is_allowed() -> None:
    # Arrange / Act
    record = _leave(start_date=date(2025, 4, 1), end_date=date(2025, 4, 1))

    # Assert
    same_day = _leave(leave_id="leave-2", start_date=date(2025, 4, 1), end_date=date(2025, 4, 1))
    next_day = _leave(leave_id="leave-3", start_date=date(2025, 4, 2), end_date=date(2025, 4, 2))
    assert record.effective_end_date == date(2025, 4, 1)
    assert record.overlaps(same_day)
    assert not record.overlaps(next_day)


def test_return_date_before_leave_start_is_rejected() -> None:
    # Arrange
    record = _leave()

    # Act / Assert
    with pytest.raises(DomainValidationError, match="復職日は休業開始日以降"):
        record.record_return(date(2025, 3, 31), StoreId("store-a"))
    with pytest.raises(DomainValidationError, match="復職日は休業開始日以降"):
        _leave(return_date=date(2025, 3, 31), return_store_id=StoreId("store-a"))


def test_return_requires_return_store_together() -> None:
    # Arrange / Act / Assert
    with pytest.raises(DomainValidationError, match="合わせて指定"):
        _leave(return_date=date(2025, 10, 1))


def test_same_store_return_carries_over_tenure() -> None:
    # Arrange
    record = _leave()

    # Act
    returned = record.record_return(date(2025, 10, 1), StoreId("store-a"))

    # Assert
    assert record.return_date is None
    assert returned.return_date == date(2025, 10, 1)
    assert returned.is_same_store_return
    assert returned.carries_over_tenure_to(StoreId("store-a"))
    assert returned.effective_end_date == date(2025, 10, 1)


def test_different_store_return_does_not_carry_over_tenure() -> None:
    # Arrange
    record = _leave()

    # Act
    returned = record.record_return(date(2025, 10, 1), StoreId("store-b"))

    # Assert
    assert not returned.is_same_store_return
    assert not returned.carries_over_tenure_to(StoreId("store-a"))
    assert not returned.carries_over_tenure_to(StoreId("store-b"))
    assert not record.carries_over_tenure_to(StoreId("store-a"))
