"""店舗コンテキストの Value Object。"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Self

from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.exceptions import InvalidStoreTransitionError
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
        ),
    )
    PREPARATION_CANCELLED = (
        "preparation_cancelled",
        StoreBusinessStatusRule(
            allowed_initial=False,
            allowed_next=frozenset(),
            is_terminal=True,
            allows_name_update=False,
        ),
    )
    OPEN = (
        "open",
        StoreBusinessStatusRule(
            allowed_initial=True,
            allowed_next=frozenset({"suspended", "closed"}),
            is_terminal=False,
            allows_name_update=True,
        ),
    )
    SUSPENDED = (
        "suspended",
        StoreBusinessStatusRule(
            allowed_initial=False,
            allowed_next=frozenset({"open", "closed"}),
            is_terminal=False,
            allows_name_update=True,
        ),
    )
    CLOSED = (
        "closed",
        StoreBusinessStatusRule(
            allowed_initial=True,
            allowed_next=frozenset({"open", "preparing"}),
            is_terminal=False,
            allows_name_update=True,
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
