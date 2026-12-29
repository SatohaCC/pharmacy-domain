"""店舗コンテキストの Value Object。"""

import itertools
import re
from dataclasses import dataclass, field
from datetime import UTC, date, time
from enum import StrEnum
from typing import Literal, Self

from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import JAPAN_TIME as JAPAN_TIME
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.exceptions import InvalidStoreTransitionError, InvalidStoreUpdateError
from app.domain.store.identifiers import StoreId
from app.domain.store.primitives import (
    Latitude,
    Longitude,
    StoreAddress,
    StoreBrandName,
    StoreBuildingSection,
    StoreName,
)


@dataclass(frozen=True, slots=True)
class StoreBusinessStatusRule:
    """店舗の営業状態ごとに適用される初期許可・遷移先・更新可否のルール。"""

    allowed_initial: bool
    allowed_next: frozenset[str]
    is_terminal: bool
    allows_name_update: bool
    allows_schedule_update: bool


class StoreBusinessStatus(StrEnum):
    """店舗の営業状態。過去店舗取込と閉店後の再開を含む 5 状態を定義する。"""

    _rule: StoreBusinessStatusRule

    def __new__(cls, value: str, rule: StoreBusinessStatusRule | None = None) -> Self:
        if not isinstance(rule, StoreBusinessStatusRule):
            raise TypeError("StoreBusinessStatus の定義には StoreBusinessStatusRule が必須です。")
        obj = str.__new__(cls, value)
        obj._value_ = value
        obj._rule = rule
        return obj

    PREPARING = (
        "preparing",
        StoreBusinessStatusRule(
            allowed_initial=True,
            allowed_next=frozenset({"open", "preparation_cancelled"}),
            is_terminal=False,
            allows_name_update=True,
            allows_schedule_update=True,
        ),
    )
    PREPARATION_CANCELLED = (
        "preparation_cancelled",
        StoreBusinessStatusRule(
            allowed_initial=False,
            allowed_next=frozenset(),
            is_terminal=True,
            allows_name_update=False,
            allows_schedule_update=True,
        ),
    )
    OPEN = (
        "open",
        StoreBusinessStatusRule(
            allowed_initial=True,
            allowed_next=frozenset({"suspended", "closed"}),
            is_terminal=False,
            allows_name_update=True,
            allows_schedule_update=True,
        ),
    )
    SUSPENDED = (
        "suspended",
        StoreBusinessStatusRule(
            allowed_initial=False,
            allowed_next=frozenset({"open", "closed"}),
            is_terminal=False,
            allows_name_update=True,
            allows_schedule_update=False,
        ),
    )
    CLOSED = (
        "closed",
        StoreBusinessStatusRule(
            allowed_initial=True,
            allowed_next=frozenset({"open", "preparing"}),
            is_terminal=False,
            allows_name_update=True,
            allows_schedule_update=False,
        ),
    )

    @property
    def is_allowed_initial(self) -> bool:
        """新規登録・過去店舗取込の初期状態として許容されるかを返す。"""
        return self._rule.allowed_initial

    @property
    def is_terminal(self) -> bool:
        """終端状態かどうかを返す。"""
        return self._rule.is_terminal

    @property
    def allows_name_update(self) -> bool:
        """通常の名称変更を許可する状態かを返す。"""
        return self._rule.allows_name_update

    @property
    def allows_schedule_update(self) -> bool:
        """営業時間の保存を許可する状態かを返す。"""
        return self._rule.allows_schedule_update

    def can_transition_to(self, target: StoreBusinessStatus) -> bool:
        """指定した営業状態への遷移が許可されているかを返す。"""
        return target.value in self._rule.allowed_next

    def validate_transition_to(self, target: StoreBusinessStatus) -> None:
        """指定した営業状態への遷移を検証する。"""
        if target == self:
            raise InvalidStoreTransitionError(
                "現在と同じ営業状態へは変更できません。",
                details={"business_status": target.value},
            )
        if not self.can_transition_to(target):
            raise InvalidStoreTransitionError(
                "現在の営業状態から指定された状態へは遷移できません。",
                details={"current_status": self.value, "target_status": target.value},
            )


class StoreSystemInputStatus(StrEnum):
    """店舗のシステム入力状態。実世界の営業状態とは独立に管理する。"""

    ENABLED = "enabled"
    READ_ONLY = "read_only"


class StoreChangeKind(StrEnum):
    """店舗履歴に残す業務操作の種別。"""

    REGISTRATION = "registration"
    NAME_CHANGE = "name_change"
    STATUS_CHANGE = "status_change"
    SYSTEM_INPUT_STATUS_CHANGE = "system_input_status_change"
    CORPORATION_CHANGE = "corporation_change"


@dataclass(frozen=True, slots=True)
class StoreRegistered:
    """店舗の新規開設・過去店舗取込イベント。"""

    name: StoreName
    corporation_id: CorporationId
    business_status: StoreBusinessStatus
    system_input_status: StoreSystemInputStatus
    effective_date: date
    recorded_at: AwareDatetime

    @property
    def kind(self) -> StoreChangeKind:
        """イベント種別を返す。"""
        return StoreChangeKind.REGISTRATION


@dataclass(frozen=True, slots=True)
class StoreRenamed:
    """店舗の名称変更イベント。"""

    name: StoreName
    effective_date: date
    recorded_at: AwareDatetime

    @property
    def kind(self) -> StoreChangeKind:
        """イベント種別を返す。"""
        return StoreChangeKind.NAME_CHANGE


@dataclass(frozen=True, slots=True)
class StoreBusinessStatusChanged:
    """店舗の営業状態変更イベント。"""

    business_status: StoreBusinessStatus
    effective_date: date
    recorded_at: AwareDatetime

    @property
    def kind(self) -> StoreChangeKind:
        """イベント種別を返す。"""
        return StoreChangeKind.STATUS_CHANGE


@dataclass(frozen=True, slots=True)
class StoreSystemInputStatusChanged:
    """店舗のシステム入力状態変更イベント。"""

    system_input_status: StoreSystemInputStatus
    effective_date: date
    recorded_at: AwareDatetime

    @property
    def kind(self) -> StoreChangeKind:
        """イベント種別を返す。"""
        return StoreChangeKind.SYSTEM_INPUT_STATUS_CHANGE


@dataclass(frozen=True, slots=True)
class StoreCorporationChanged:
    """店舗の所属法人（開設者）変更イベント。"""

    corporation_id: CorporationId
    effective_date: date
    recorded_at: AwareDatetime

    @property
    def kind(self) -> StoreChangeKind:
        """イベント種別を返す。"""
        return StoreChangeKind.CORPORATION_CHANGE


type StoreUpdateEvent = (
    StoreRenamed
    | StoreBusinessStatusChanged
    | StoreSystemInputStatusChanged
    | StoreCorporationChanged
)
type StoreChangeEvent = StoreRegistered | StoreUpdateEvent


@dataclass(frozen=True, slots=True)
class StoreSnapshot:
    """指定日・記録時点で解決された店舗の状態スナップショット。"""

    store_id: StoreId
    corporation_id: CorporationId
    name: StoreName
    business_status: StoreBusinessStatus
    system_input_status: StoreSystemInputStatus
    period: EffectiveDateRange
    created_at: AwareDatetime
    updated_at: AwareDatetime
    event_recorded_at: AwareDatetime
    kind: StoreChangeKind


@dataclass(frozen=True, slots=True)
class StoreCorporationPeriod:
    """店舗の所属法人（開設者）の有効期間投影 Value Object。"""

    store_id: StoreId
    corporation_id: CorporationId
    period: EffectiveDateRange
    recorded_at: AwareDatetime


@dataclass(frozen=True, slots=True)
class GeoCoordinates:
    """物理拠点の緯度・経度ペアを表す Value Object。"""

    latitude: Latitude
    longitude: Longitude

    @classmethod
    def from_optional(
        cls, latitude: int | float | None, longitude: int | float | None
    ) -> GeoCoordinates | None:
        """緯度・経度の両方指定時は GeoCoordinates を返し、片側のみの指定は拒否する。"""
        if latitude is None and longitude is None:
            return None
        if latitude is None or longitude is None:
            raise DomainValidationError(
                "緯度と経度は両方指定するか、両方省略してください。",
                details={"field": "coordinates"},
            )
        return cls(
            latitude=Latitude.parse(latitude),
            longitude=Longitude.parse(longitude),
        )


@dataclass(frozen=True, slots=True)
class StoreLocationCompliance:
    """物理拠点の設備・敷地内禁煙・医療機関独立性の確認状態を表す Value Object。"""

    has_privacy_counter: bool = False
    is_smoke_free_premises: bool = False
    is_independent_from_medical_institution: bool = False

    def __post_init__(self) -> None:
        for field_name, val in (
            ("has_privacy_counter", self.has_privacy_counter),
            ("is_smoke_free_premises", self.is_smoke_free_premises),
            (
                "is_independent_from_medical_institution",
                self.is_independent_from_medical_institution,
            ),
        ):
            if not isinstance(val, bool):
                raise DomainValidationError(
                    "拠点の確認フラグは真偽値で指定してください。",
                    details={"field": field_name},
                )


@dataclass(frozen=True, slots=True)
class StoreLocationRevision:
    """物理拠点の記録時点ごとの改訂内容を表す Value Object。"""

    address: StoreAddress
    section: StoreBuildingSection | None
    coordinates: GeoCoordinates | None
    compliance: StoreLocationCompliance
    period: EffectiveDateRange
    recorded_at: AwareDatetime


@dataclass(frozen=True, slots=True)
class StoreBrandAssignmentRevision:
    """店舗屋号割当の記録時点ごとの改訂内容を表す Value Object。"""

    brand_name: StoreBrandName
    period: EffectiveDateRange
    recorded_at: AwareDatetime
    catalog_brand_id: str | None = None


class FacilityLicenseKind(StrEnum):
    """店舗に紐づく行政許可の種別。"""

    PHARMACY_OPENING = "pharmacy_opening"
    NARCOTICS_RETAIL = "narcotics_retail"
    STORE_SALES = "store_sales"
    OTHER = "other"


class PublicProgramKind(StrEnum):
    """公費負担医療・労災・介護保険の指定制度の種別。"""

    PUBLIC_ASSISTANCE = "public_assistance"
    INDEPENDENCE_SUPPORT_MENTAL = "independence_support_mental"
    INDEPENDENCE_SUPPORT_REHABILITATION = "independence_support_rehabilitation"
    INDEPENDENCE_SUPPORT_DEVELOPMENT = "independence_support_development"
    INTRACTABLE_DISEASE = "intractable_disease"
    TUBERCULOSIS = "tuberculosis"
    WORKERS_COMPENSATION = "workers_compensation"
    LONG_TERM_CARE = "long_term_care"
    OTHER = "other"


class PharmacyRecognitionKind(StrEnum):
    """薬局認定の区分（地域連携薬局・専門医療機関連携薬局・健康増進支援薬局等）。"""

    REGIONAL_PARTNERSHIP = "regional_partnership"
    SPECIALIZED_MEDICAL_PARTNERSHIP = "specialized_medical_partnership"
    HEALTH_PROMOTION_SUPPORT = "health_promotion_support"
    OTHER = "other"


class PharmacyRecognitionStatus(StrEnum):
    """薬局認定の確認状態。更新申請中と認定確認済みを分離して管理する。"""

    APPLICATION_PENDING = "application_pending"
    CONFIRMED = "confirmed"
    REVOKED = "revoked"

    @property
    def is_effective(self) -> bool:
        """認定として効力を持つ確認済み状態かを返す。申請中・失効は効力を持たない。"""
        return self is PharmacyRecognitionStatus.CONFIRMED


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
    if any(previous.end > current.start for previous, current in itertools.pairwise(ordered)):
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


@dataclass(frozen=True, slots=True)
class StoreHistory:
    """店舗の時点照会と履歴参照に使う追記済みイベント列。"""

    id: StoreId
    events: tuple[StoreChangeEvent, ...]

    def __post_init__(self) -> None:
        if not self.events:
            raise DomainValidationError("店舗には少なくとも1件の登録イベントが必要です。")
        first = self.events[0]
        if not isinstance(first, StoreRegistered):
            raise DomainValidationError("店舗イベント列の先頭は登録イベントである必要があります。")
        if any(isinstance(ev, StoreRegistered) for ev in self.events[1:]):
            raise DomainValidationError("登録イベントは先頭以外の位置に含められません。")
        if not first.business_status.is_allowed_initial:
            raise InvalidStoreTransitionError(
                "この営業状態では店舗を新規登録・取込できません。",
                details={"business_status": first.business_status.value},
            )
        if any(
            earlier.recorded_at.value.astimezone(UTC) >= later.recorded_at.value.astimezone(UTC)
            for earlier, later in zip(self.events, self.events[1:], strict=False)
        ):
            raise DomainValidationError(
                "記録日時は直前のイベントより後の日時である必要があります。",
                details={"field": "recorded_at"},
            )
        reg_date = first.effective_date
        latest_status_date = reg_date
        latest_status = first.business_status
        latest_corp_date = reg_date
        latest_corp_id = first.corporation_id
        for ev in self.events[1:]:
            if ev.effective_date < reg_date:
                raise InvalidStoreUpdateError(
                    "店舗の登録開始日より前の効力日は指定できません。",
                    details={"field": "effective_date"},
                )
            if isinstance(ev, StoreBusinessStatusChanged):
                if ev.effective_date < latest_status_date:
                    raise InvalidStoreTransitionError(
                        "記録済みの営業状態変更日より前の効力日へ遡及変更はできません。",
                        details={"field": "effective_date"},
                    )
                latest_status.validate_transition_to(ev.business_status)
                latest_status = ev.business_status
                latest_status_date = ev.effective_date
            elif isinstance(ev, StoreCorporationChanged):
                if ev.effective_date <= latest_corp_date:
                    raise InvalidStoreUpdateError(
                        "所属法人切替日は現在の所属法人開始日より後の日付を指定してください。",
                        details={"field": "effective_date"},
                    )
                if ev.corporation_id == latest_corp_id:
                    raise InvalidStoreUpdateError(
                        "現在と同じ法人へは切り替えできません。",
                        details={"corporation_id": ev.corporation_id.value},
                    )
                latest_corp_date = ev.effective_date
                latest_corp_id = ev.corporation_id

    def snapshot_at(
        self, as_of: date, recorded_as_of: AwareDatetime | None = None
    ) -> StoreSnapshot | None:
        """指定日・指定記録時点の店舗状態を返す。"""
        return project_store_snapshot(self.id, self.events, as_of, recorded_as_of)

    def history_snapshots(self) -> tuple[StoreSnapshot, ...]:
        """各イベント記録時点の追記順スナップショット列を返す。"""
        result: list[StoreSnapshot] = []
        for ev in self.events:
            snap = self.snapshot_at(ev.effective_date, recorded_as_of=ev.recorded_at)
            assert snap is not None
            result.append(snap)
        return tuple(result)

    def corporation_periods(
        self,
        *,
        as_of: date | None = None,
        recorded_as_of: AwareDatetime | None = None,
    ) -> tuple[StoreCorporationPeriod, ...]:
        """店舗の所属法人（開設者）の有効期間履歴を半開区間で投影して返す。"""
        recorded = _recorded_events(self.events, recorded_as_of)
        corp_events = [
            ev for ev in recorded if isinstance(ev, (StoreRegistered, StoreCorporationChanged))
        ]
        if not corp_events:
            return ()
        periods: list[StoreCorporationPeriod] = []
        for idx, ev in enumerate(corp_events):
            next_ev = corp_events[idx + 1] if idx + 1 < len(corp_events) else None
            period = EffectiveDateRange(
                ev.effective_date,
                next_ev.effective_date if next_ev is not None else None,
            )
            if as_of is not None and not period.contains(as_of):
                continue
            periods.append(
                StoreCorporationPeriod(
                    store_id=self.id,
                    corporation_id=ev.corporation_id,
                    period=period,
                    recorded_at=ev.recorded_at,
                )
            )
        return tuple(periods)


def project_store_snapshot(
    store_id: StoreId,
    events: tuple[StoreChangeEvent, ...],
    as_of: date,
    recorded_as_of: AwareDatetime | None = None,
) -> StoreSnapshot | None:
    """登録・項目ごとの候補・次の効力日から指定日の状態を投影する。"""
    recorded = _recorded_events(events, recorded_as_of)
    if not recorded or as_of < recorded[0].effective_date:
        return None

    active = [(idx, ev) for idx, ev in enumerate(recorded) if ev.effective_date <= as_of]

    def _latest_for(
        event_types: tuple[type[StoreChangeEvent], ...],
    ) -> tuple[int, StoreChangeEvent]:
        candidates = [(idx, ev) for idx, ev in active if isinstance(ev, event_types)]
        return max(candidates, key=lambda pair: (pair[1].effective_date, pair[0]))

    name_idx, name_ev = _latest_for((StoreRegistered, StoreRenamed))
    corp_idx, corp_ev = _latest_for((StoreRegistered, StoreCorporationChanged))
    status_idx, status_ev = _latest_for((StoreRegistered, StoreBusinessStatusChanged))
    input_idx, input_ev = _latest_for((StoreRegistered, StoreSystemInputStatusChanged))

    assert isinstance(name_ev, StoreRegistered | StoreRenamed)
    assert isinstance(corp_ev, StoreRegistered | StoreCorporationChanged)
    assert isinstance(status_ev, StoreRegistered | StoreBusinessStatusChanged)
    assert isinstance(input_ev, StoreRegistered | StoreSystemInputStatusChanged)

    chosen = (
        (name_idx, name_ev),
        (corp_idx, corp_ev),
        (status_idx, status_ev),
        (input_idx, input_ev),
    )
    _, latest_ev = max(chosen, key=lambda pair: (pair[1].effective_date, pair[0]))
    start = max(ev.effective_date for _, ev in chosen)
    later_dates = [ev.effective_date for ev in recorded if ev.effective_date > as_of]
    end = min(later_dates) if later_dates else None

    return StoreSnapshot(
        store_id=store_id,
        corporation_id=corp_ev.corporation_id,
        name=name_ev.name,
        business_status=status_ev.business_status,
        system_input_status=input_ev.system_input_status,
        period=EffectiveDateRange(start, end),
        created_at=recorded[0].recorded_at,
        updated_at=max(chosen, key=lambda pair: pair[0])[1].recorded_at,
        event_recorded_at=latest_ev.recorded_at,
        kind=latest_ev.kind,
    )


def _recorded_events(
    events: tuple[StoreChangeEvent, ...], recorded_as_of: AwareDatetime | None
) -> tuple[StoreChangeEvent, ...]:
    if recorded_as_of is None:
        return events
    cutoff = recorded_as_of.value.astimezone(UTC)
    return tuple(event for event in events if event.recorded_at.value.astimezone(UTC) <= cutoff)


type StoreOperationData = StoreContact | StoreSchedule | StorePostings


@dataclass(frozen=True, slots=True)
class StoreOperationRevision[T: StoreOperationData]:
    """連絡先・営業日時・掲示のいずれか一つの、効力日付き追記改訂。"""

    valid_from: date
    recorded_at: AwareDatetime
    data: T = field(repr=False)
