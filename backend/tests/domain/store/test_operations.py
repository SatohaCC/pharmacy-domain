"""曜日別・日別営業時間と輪番、掲示確認のドメイン検証。"""

from collections.abc import Callable
from datetime import date, time

import pytest

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.store.value_objects import (
    HolidayRotation,
    OpeningDayException,
    OpeningInterval,
    PostingConfirmation,
    StorePostings,
    StoreSchedule,
    WeeklyOpeningHours,
)

_MONDAY = date(2026, 6, 1)
_TUESDAY = date(2026, 6, 2)


@pytest.mark.parametrize(
    ("start", "end"),
    [("17:00", "09:00"), ("09:00", "09:00"), ("9:00", "17:00"), ("24:00", "24:01")],
)
def test_interval_rejects_non_increasing_or_invalid_local_time(start: str, end: str) -> None:
    with pytest.raises(DomainValidationError, match="開始より後"):
        OpeningInterval(start, end)


@pytest.mark.parametrize(
    "build",
    [
        lambda intervals: WeeklyOpeningHours(1, intervals),
        lambda intervals: OpeningDayException(_MONDAY, "holiday", intervals),
        lambda intervals: HolidayRotation(_MONDAY, intervals),
    ],
)
def test_each_schedule_kind_rejects_overlapping_intervals(
    build: Callable[[tuple[OpeningInterval, ...]], object],
) -> None:
    intervals = (OpeningInterval("13:00", "17:00"), OpeningInterval("09:00", "14:00"))

    with pytest.raises(DomainValidationError, match="重複"):
        build(intervals)


def test_daily_hours_are_half_open_and_allow_adjacent_intervals_and_midnight() -> None:
    morning = OpeningInterval("09:00", "12:00")
    afternoon = OpeningInterval("12:00", "17:00")
    late = OpeningInterval("22:00", "24:00")
    schedule = StoreSchedule(weekly=(WeeklyOpeningHours(1, (late, afternoon, morning)),))

    hours = schedule.hours_on(_MONDAY)

    assert hours.opening_intervals == (morning, afternoon, late)
    assert hours.classify(time(8, 59, 59)) == "outside_hours"
    assert hours.classify(time(9)) == "within_business_hours"
    assert hours.classify(time(12)) == "within_business_hours"
    assert hours.classify(time(17)) == "outside_hours"
    assert hours.classify(time(23, 59, 59)) == "within_business_hours"
    assert schedule.hours_on(_TUESDAY).classify(time(0)) == "outside_hours"


def test_special_opening_overrides_weekday_and_preserves_regular_hours() -> None:
    regular = OpeningInterval("09:00", "17:00")
    special = OpeningInterval("12:00", "14:00")
    schedule = StoreSchedule(
        weekly=(WeeklyOpeningHours(1, (regular,)),),
        exceptions=(OpeningDayException(_MONDAY, "special_opening", (special,)),),
    )

    hours = schedule.hours_on(_MONDAY)

    assert hours.regular_intervals == (regular,)
    assert hours.opening_intervals == (special,)
    assert hours.exception_kind == "special_opening"
    assert hours.classify(time(10)) == "outside_hours"
    assert hours.classify(time(13)) == "within_business_hours"


def test_rotation_applies_during_its_windows_and_temporary_closure_applies_elsewhere() -> None:
    regular = OpeningInterval("09:00", "17:00")
    duty = OpeningInterval("12:00", "13:00")
    schedule = StoreSchedule(
        weekly=(WeeklyOpeningHours(1, (regular,)), WeeklyOpeningHours(2, (regular,))),
        exceptions=(
            OpeningDayException(_MONDAY, "temporary_closure", ()),
            OpeningDayException(_TUESDAY, "holiday", ()),
        ),
        rotations=(HolidayRotation(_MONDAY, (duty,)), HolidayRotation(_TUESDAY, (duty,))),
    )

    monday = schedule.hours_on(_MONDAY)
    tuesday = schedule.hours_on(_TUESDAY)

    assert monday.opening_intervals == tuesday.opening_intervals == ()
    assert monday.classify(time(11)) == "temporary_closure"
    assert monday.classify(time(12)) == tuesday.classify(time(12)) == "holiday_rotation"
    assert monday.classify(time(13)) == "temporary_closure"
    assert tuesday.classify(time(13)) == "outside_hours"


def test_schedule_rejects_duplicate_weekdays_and_dates_and_invalid_exception_content() -> None:
    interval = OpeningInterval("09:00", "12:00")
    weekly = WeeklyOpeningHours(1, (interval,))
    exception = OpeningDayException(_MONDAY, "holiday", ())
    rotation = HolidayRotation(_MONDAY, (interval,))

    with pytest.raises(DomainValidationError, match=r"重複|一つ"):
        StoreSchedule(weekly=(weekly, weekly))
    with pytest.raises(DomainValidationError, match=r"重複|一つ"):
        StoreSchedule(exceptions=(exception, exception))
    with pytest.raises(DomainValidationError, match=r"重複|一つ"):
        StoreSchedule(rotations=(rotation, rotation))
    with pytest.raises(DomainValidationError, match="臨時休業"):
        OpeningDayException(_MONDAY, "temporary_closure", (interval,))
    with pytest.raises(DomainValidationError, match="特別営業"):
        OpeningDayException(_MONDAY, "special_opening", ())
    with pytest.raises(DomainValidationError, match="休日輪番"):
        HolidayRotation(_MONDAY, ())


def test_postings_reject_duplicate_topics() -> None:
    topic = PostingConfirmation("opening_hours", True, False)
    duplicate = PostingConfirmation("opening_hours", False, True)

    with pytest.raises(DomainValidationError, match="重複"):
        StorePostings((topic, duplicate))


def test_weekday_rejects_boolean() -> None:
    with pytest.raises(DomainValidationError, match="曜日"):
        WeeklyOpeningHours(True, ())
