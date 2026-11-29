"""店舗の連絡先・営業日時・掲示確認に関する値と判定規則を定義する。"""

import re
from dataclasses import dataclass, field
from datetime import date, time, timedelta, timezone
from typing import Literal

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime

JAPAN_TIME = timezone(timedelta(hours=9), "JST")

type DayExceptionKind = Literal["special_opening", "temporary_closure", "holiday"]
type OpeningStatus = Literal[
    "within_business_hours", "outside_hours", "temporary_closure", "holiday_rotation"
]
type PostingTopic = Literal[
    "opening_hours",
    "night_holiday_surcharge_hours",
    "dispensing_fee_schedule",
    "notified_facility_standards",
    "free_itemized_statement_including_zero_payment",
    "itemized_statement_opt_out",
    "online_eligibility_verification",
    "selected_medical_care",
    "combined_insurance_medical_expenses",
]

_CONTACT_NUMBER = re.compile(r"\+?[0-9][0-9 ()-]{2,30}[0-9]")
_EMAIL = re.compile(r"[^@\s\x00-\x1f\x7f]+@[^@\s\x00-\x1f\x7f]+\.[^@\s\x00-\x1f\x7f]+")
_LOCAL_TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")


def _contact_value(
    value: str | None, field_name: str, pattern: re.Pattern[str], limit: int
) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if len(value) > limit or pattern.fullmatch(value) is None:
        raise DomainValidationError(
            "連絡先の形式を確認してください。",
            details={"field": field_name},
        )
    return value


@dataclass(frozen=True, slots=True)
class StoreContact:
    """店舗の公開連絡先。各連絡手段は登録されていない場合がある。"""

    phone: str | None = None
    fax: str | None = None
    email: str | None = None

    def __post_init__(self) -> None:
        for name in ("phone", "fax"):
            value = _contact_value(getattr(self, name), name, _CONTACT_NUMBER, 32)
            object.__setattr__(self, name, value)
        object.__setattr__(self, "email", _contact_value(self.email, "email", _EMAIL, 254))


def _minutes(value: str) -> int:
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


@dataclass(frozen=True, slots=True, order=True)
class OpeningInterval:
    """日本時間の半開区間 [start, end)。翌日にまたがる場合は日ごとに登録する。"""

    start: str
    end: str

    def __post_init__(self) -> None:
        if (
            _LOCAL_TIME.fullmatch(self.start) is None
            or (self.end != "24:00" and _LOCAL_TIME.fullmatch(self.end) is None)
            or self.start >= self.end
        ):
            raise DomainValidationError(
                "時間帯は開始より後に終了する HH:MM 形式で指定してください。"
                "終了のみ 24:00 を指定できます。",
                details={"field": "intervals"},
            )

    def contains(self, local_time: time) -> bool:
        """指定の時刻が開始時刻以上・終了時刻未満かを返す。"""
        minute = local_time.hour * 60 + local_time.minute
        return _minutes(self.start) <= minute < _minutes(self.end)


def _validated_intervals(
    intervals: tuple[OpeningInterval, ...], *, field_name: str
) -> tuple[OpeningInterval, ...]:
    ordered = tuple(sorted(intervals))
    if any(
        previous.end > current.start
        for previous, current in zip(ordered, ordered[1:], strict=False)
    ):
        raise DomainValidationError(
            "同じ日の時間帯を重複して登録できません。",
            details={"field": field_name},
        )
    return ordered


@dataclass(frozen=True, slots=True)
class WeeklyOpeningHours:
    """ISO 曜日（月曜 1 から日曜 7）ごとの通常営業時間。"""

    weekday: int
    intervals: tuple[OpeningInterval, ...]

    def __post_init__(self) -> None:
        if type(self.weekday) is not int or not 1 <= self.weekday <= 7:
            raise DomainValidationError(
                "曜日は 1 から 7 で指定してください。", details={"field": "weekday"}
            )
        object.__setattr__(
            self, "intervals", _validated_intervals(self.intervals, field_name="weekly")
        )


@dataclass(frozen=True, slots=True)
class OpeningDayException:
    """指定日に通常営業時間を上書きする特別営業・臨時休業・祝日例外。"""

    on: date
    kind: DayExceptionKind
    intervals: tuple[OpeningInterval, ...]

    def __post_init__(self) -> None:
        if (self.kind == "temporary_closure" and self.intervals) or (
            self.kind == "special_opening" and not self.intervals
        ):
            raise DomainValidationError(
                "特別営業には時間帯を指定し、臨時休業の時間帯は空にしてください。",
                details={"field": "exceptions"},
            )
        object.__setattr__(
            self, "intervals", _validated_intervals(self.intervals, field_name="exceptions")
        )


@dataclass(frozen=True, slots=True)
class HolidayRotation:
    """指定日に休日輪番として対応する時間帯。"""

    on: date
    intervals: tuple[OpeningInterval, ...]

    def __post_init__(self) -> None:
        if not self.intervals:
            raise DomainValidationError(
                "休日輪番には時間帯を指定してください。", details={"field": "rotations"}
            )
        object.__setattr__(
            self, "intervals", _validated_intervals(self.intervals, field_name="rotations")
        )


@dataclass(frozen=True, slots=True)
class DailyOpeningHours:
    """指定日の通常・例外適用後・休日輪番の各営業時間。"""

    on: date
    regular_intervals: tuple[OpeningInterval, ...]
    opening_intervals: tuple[OpeningInterval, ...]
    rotation_intervals: tuple[OpeningInterval, ...]
    exception_kind: DayExceptionKind | None

    def classify(self, local_time: time) -> OpeningStatus:
        """輪番、臨時休業、営業、時間外の順で日本時間の時刻を判定する。"""
        if any(interval.contains(local_time) for interval in self.rotation_intervals):
            return "holiday_rotation"
        if self.exception_kind == "temporary_closure":
            return "temporary_closure"
        if any(interval.contains(local_time) for interval in self.opening_intervals):
            return "within_business_hours"
        return "outside_hours"


@dataclass(frozen=True, slots=True)
class StoreSchedule:
    """曜日別営業時間と日付別の上書き・輪番を持つ営業日時の設定。"""

    weekly: tuple[WeeklyOpeningHours, ...] = ()
    exceptions: tuple[OpeningDayException, ...] = ()
    rotations: tuple[HolidayRotation, ...] = ()

    def __post_init__(self) -> None:
        for field_name, keys in (
            ("weekly", {item.weekday for item in self.weekly}),
            ("exceptions", {item.on for item in self.exceptions}),
            ("rotations", {item.on for item in self.rotations}),
        ):
            if len(keys) != len(getattr(self, field_name)):
                raise DomainValidationError(
                    "同じ曜日または日付の設定は一つにまとめてください。",
                    details={"field": field_name},
                )

    def hours_on(self, day: date) -> DailyOpeningHours:
        """指定日について曜日別営業時間に日別設定を適用する。"""
        regular = next(
            (item.intervals for item in self.weekly if item.weekday == day.isoweekday()), ()
        )
        exception = next((item for item in self.exceptions if item.on == day), None)
        rotation = next((item.intervals for item in self.rotations if item.on == day), ())
        return DailyOpeningHours(
            on=day,
            regular_intervals=regular,
            opening_intervals=exception.intervals if exception is not None else regular,
            rotation_intervals=rotation,
            exception_kind=exception.kind if exception is not None else None,
        )


@dataclass(frozen=True, slots=True)
class PostingConfirmation:
    """一つの掲示項目について薬局内外と自局サイトを個別に確認する。"""

    topic: PostingTopic
    premises_confirmed: bool
    website_confirmed: bool

    def __post_init__(self) -> None:
        if type(self.premises_confirmed) is not bool or type(self.website_confirmed) is not bool:
            raise DomainValidationError(
                "掲示確認フラグは真偽値で指定してください。",
                details={"field": "confirmations"},
            )


@dataclass(frozen=True, slots=True)
class StorePostings:
    """店舗の掲示・掲載確認項目。省略された項目は未確認として扱う。"""

    confirmations: tuple[PostingConfirmation, ...]

    def __post_init__(self) -> None:
        if len({item.topic for item in self.confirmations}) != len(self.confirmations):
            raise DomainValidationError(
                "同じ掲示項目を重複して登録できません。", details={"field": "confirmations"}
            )


type StoreOperationData = StoreContact | StoreSchedule | StorePostings


@dataclass(frozen=True, slots=True)
class StoreOperationRevision[T: StoreOperationData]:
    """連絡先・営業日時・掲示のいずれか一つの、効力日付き追記改訂。"""

    valid_from: date
    recorded_at: AwareDatetime
    data: T = field(repr=False)
