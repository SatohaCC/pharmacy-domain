"""薬局店舗の現在状態と変更ルール。"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, timedelta

from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.exceptions import (
    InvalidStoreTransitionError,
    InvalidStoreUpdateError,
    OverlappingStoreBrandPeriodError,
    OverlappingStoreLocationPeriodError,
)
from app.domain.store.identifiers import (
    FacilityLicenseId,
    InsuranceDesignationId,
    StoreBrandAssignmentId,
    StoreId,
    StoreLocationId,
)
from app.domain.store.primitives import (
    InsurancePharmacyCode,
    StoreAddress,
    StoreBrandName,
    StoreBuildingSection,
    StoreName,
)
from app.domain.store.value_objects import (
    FacilityLicenseKind,
    GeoCoordinates,
    StoreBusinessStatus,
    StoreBusinessStatusChanged,
    StoreCorporationChanged,
    StoreLocationCompliance,
    StoreRegistered,
    StoreRenamed,
    StoreSystemInputStatus,
    StoreSystemInputStatusChanged,
)


@dataclass(frozen=True, slots=True)
class PharmacyStore:
    """基準日時点の店舗。更新操作は検証済みの変更イベントを返す。"""

    id: StoreId
    name: StoreName
    corporation_id: CorporationId
    business_status: StoreBusinessStatus
    system_input_status: StoreSystemInputStatus
    created_at: AwareDatetime
    updated_at: AwareDatetime

    def register(self, *, effective_from: date) -> StoreRegistered:
        """初期状態を検証し、登録イベントを生成する。"""
        if not self.business_status.is_allowed_initial:
            raise InvalidStoreTransitionError(
                "この営業状態では店舗を新規登録・取込できません。",
                details={"business_status": self.business_status.value},
            )
        return StoreRegistered(
            name=self.name,
            corporation_id=self.corporation_id,
            business_status=self.business_status,
            system_input_status=self.system_input_status,
            effective_date=effective_from,
            recorded_at=self.created_at,
        )

    def rename(
        self, name: StoreName, *, effective_date: date, recorded_at: AwareDatetime
    ) -> StoreRenamed:
        """効力日時点の営業状態と店舗名を確認して改称する。"""
        if not self.business_status.allows_name_update:
            raise InvalidStoreUpdateError(
                "準備中止の店舗の名称は変更できません。",
                details={"business_status": self.business_status.value},
            )
        if name == self.name:
            raise InvalidStoreUpdateError(
                "変更後の店舗名が現在と同じです。",
                details={"field": "name"},
            )
        return StoreRenamed(name, effective_date, recorded_at)

    def change_business_status(
        self,
        new_status: StoreBusinessStatus,
        *,
        effective_date: date,
        recorded_at: AwareDatetime,
        latest_status_date: date,
    ) -> StoreBusinessStatusChanged:
        """直近の状態変更日と、効力日時点の営業状態を確認して遷移する。"""
        if effective_date < latest_status_date:
            raise InvalidStoreTransitionError(
                "記録済みの営業状態変更日より前の効力日へ遡及変更はできません。",
                details={"field": "effective_date"},
            )
        self.business_status.validate_transition_to(new_status)
        return StoreBusinessStatusChanged(new_status, effective_date, recorded_at)

    def change_system_input_status(
        self,
        new_status: StoreSystemInputStatus,
        *,
        effective_date: date,
        recorded_at: AwareDatetime,
    ) -> StoreSystemInputStatusChanged:
        """効力日時点の入力状態を確認して切り替える。"""
        if new_status == self.system_input_status:
            raise InvalidStoreTransitionError(
                "現在と同じシステム入力状態へは変更できません。",
                details={"system_input_status": new_status.value},
            )
        return StoreSystemInputStatusChanged(new_status, effective_date, recorded_at)

    def transfer_corporation(
        self,
        new_corporation_id: CorporationId,
        *,
        effective_date: date,
        recorded_at: AwareDatetime,
        latest_transfer_date: date,
    ) -> StoreCorporationChanged:
        """直近の所属法人開始日と所属法人を確認して切り替える。"""
        if effective_date <= latest_transfer_date:
            raise InvalidStoreUpdateError(
                "所属法人切替日は現在の所属法人開始日より後の日付を指定してください。",
                details={"field": "effective_date"},
            )
        if new_corporation_id == self.corporation_id:
            raise InvalidStoreUpdateError(
                "現在と同じ法人へは切り替えできません。",
                details={"corporation_id": new_corporation_id.value},
            )
        return StoreCorporationChanged(new_corporation_id, effective_date, recorded_at)


def _ensure_recorded_after(previous: AwareDatetime, current: AwareDatetime) -> None:
    if current.value.astimezone(UTC) <= previous.value.astimezone(UTC):
        raise DomainValidationError(
            "記録日時は直前の記録より後の日時である必要があります。",
            details={"field": "recorded_at"},
        )


@dataclass(frozen=True, slots=True)
class StoreLocation:
    """店舗の物理拠点（移転履歴・設備・禁煙・独立性確認）を表す独立集約。"""

    id: StoreLocationId
    store_id: StoreId
    address: StoreAddress
    section: StoreBuildingSection | None
    coordinates: GeoCoordinates | None
    compliance: StoreLocationCompliance
    period: EffectiveDateRange
    recorded_at: AwareDatetime

    def close_at(self, end_date: date, *, recorded_at: AwareDatetime) -> StoreLocation:
        """指定日で物理拠点の利用期間を終了した状態を返す。"""
        _ensure_recorded_after(self.recorded_at, recorded_at)
        return replace(
            self,
            period=self.period.close_at(end_date),
            recorded_at=recorded_at,
        )

    def update(
        self,
        *,
        address: StoreAddress,
        section: StoreBuildingSection | None,
        coordinates: GeoCoordinates | None,
        compliance: StoreLocationCompliance,
        recorded_at: AwareDatetime,
    ) -> StoreLocation:
        """物理拠点の所在地詳細・設備・確認状態を更新した状態を返す。"""
        _ensure_recorded_after(self.recorded_at, recorded_at)
        return replace(
            self,
            address=address,
            section=section,
            coordinates=coordinates,
            compliance=compliance,
            recorded_at=recorded_at,
        )


@dataclass(frozen=True, slots=True)
class StoreBrandAssignment:
    """店舗への屋号・ブランド適用期間を表す独立集約。"""

    id: StoreBrandAssignmentId
    store_id: StoreId
    brand_name: StoreBrandName
    period: EffectiveDateRange
    recorded_at: AwareDatetime
    catalog_brand_id: str | None = None

    def end(self, *, end_date: date, recorded_at: AwareDatetime) -> StoreBrandAssignment:
        """指定日で屋号の適用期間を終了した状態を返す。"""
        _ensure_recorded_after(self.recorded_at, recorded_at)
        return replace(
            self,
            period=self.period.close_at(end_date),
            recorded_at=recorded_at,
        )


def validate_store_location_no_overlap(
    candidate: StoreLocation, existing: Iterable[StoreLocation]
) -> None:
    """同一店舗内で物理拠点の利用期間が重複しないことを検証する。"""
    for other in existing:
        if other.id == candidate.id:
            continue
        if candidate.period.overlaps(other.period):
            raise OverlappingStoreLocationPeriodError()


def validate_store_brand_no_overlap(
    candidate: StoreBrandAssignment, existing: Iterable[StoreBrandAssignment]
) -> None:
    """同一店舗内で屋号の適用期間が重複しないことを検証する。"""
    for other in existing:
        if other.id == candidate.id:
            continue
        if candidate.period.overlaps(other.period):
            raise OverlappingStoreBrandPeriodError()


@dataclass(frozen=True, slots=True)
class FacilityLicense:
    """一つの店舗に紐づく許可世代の指定記録時点での状態。"""

    id: FacilityLicenseId
    store_id: StoreId
    kind: FacilityLicenseKind
    holder: str
    issuer: str
    number: str
    period: EffectiveDateRange
    expires_on: date | None
    confirmed: bool
    recorded_at: AwareDatetime
    predecessor_id: FacilityLicenseId | None = None

    def __post_init__(self) -> None:
        for name, raw, max_length in (
            ("holder", self.holder, 200),
            ("issuer", self.issuer, 200),
            ("number", self.number, 100),
        ):
            value = raw.strip()
            if (
                not value
                or len(value) > max_length
                or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
            ):
                raise DomainValidationError(
                    "行政許可の必須項目の長さまたは文字を確認してください。",
                    details={"field": name, "max_length": max_length},
                )
            object.__setattr__(self, name, value)
        if self.expires_on is not None and self.expires_on < self.period.valid_from:
            raise DomainValidationError(
                "有効期限は有効開始日以降の日付を指定してください。",
                details={"field": "expires_on"},
            )
        if self.kind is FacilityLicenseKind.NARCOTICS_RETAIL and self.expires_on is None:
            raise DomainValidationError(
                "麻薬小売業免許には有効期限が必要です。",
                details={"field": "expires_on"},
            )
        if type(self.confirmed) is not bool:
            raise DomainValidationError(
                "確認状態は真偽値で指定してください。", details={"field": "confirmed"}
            )
        if self.id == self.predecessor_id:
            raise DomainValidationError("同じ許可を更新元に指定できません。")

    @property
    def active_period(self) -> EffectiveDateRange:
        """書類の期限日を含む有効期間を半開区間に変換する。"""
        if self.expires_on is None or self.expires_on == date.max:
            return self.period
        expiry_end = self.expires_on + timedelta(days=1)
        end = min(self.period.valid_to, expiry_end) if self.period.valid_to else expiry_end
        return EffectiveDateRange(self.period.valid_from, end)

    def is_valid_on(self, as_of: date) -> bool:
        """対象日が許可の適用期間内かつ期限内かを判定する。"""
        return self.active_period.contains(as_of)

    def supersede_with(self, successor: FacilityLicense) -> FacilityLicense:
        """同一店舗・同一種別の後継世代で旧世代の適用を終了する。"""
        switch_date = successor.period.valid_from
        if (
            successor.predecessor_id != self.id
            or successor.store_id != self.store_id
            or successor.kind is not self.kind
            or switch_date <= self.period.valid_from
        ):
            raise DomainValidationError(
                "更新元は同一店舗・同一種別の先行する許可を指定してください。",
                details={"field": "predecessor_id"},
            )
        if not self.period.contains(switch_date):
            return self
        return replace(
            self, period=self.period.close_at(switch_date), recorded_at=successor.recorded_at
        )


@dataclass(frozen=True, slots=True)
class InsuranceDesignation:
    """店舗に対する保険薬局指定の改訂を表す。"""

    id: InsuranceDesignationId
    store_id: StoreId
    corporation_id: CorporationId
    code: InsurancePharmacyCode
    designated_on: date
    period: EffectiveDateRange
    recorded_at: AwareDatetime
    predecessor_id: InsuranceDesignationId | None = None
    electronic_certificate_installed_at: AwareDatetime | None = None
    activated_at: AwareDatetime | None = None

    def __post_init__(self) -> None:
        if self.predecessor_id == self.id:
            raise DomainValidationError(
                "同じ保険薬局指定を承継元に指定できません。", details={"field": "predecessor_id"}
            )
        if self.activated_at is not None and self.electronic_certificate_installed_at is None:
            raise DomainValidationError(
                "電子証明書を確認してから保険薬局コードを適用してください。",
                details={"field": "electronic_certificate_installed_at"},
            )

    def confirm_certificate(
        self, installed_at: AwareDatetime, *, now: AwareDatetime, recorded_at: AwareDatetime
    ) -> InsuranceDesignation:
        """実際にインストールした日時を保存する。"""
        if installed_at.value.astimezone(UTC) > now.value.astimezone(UTC):
            raise DomainValidationError(
                "電子証明書のインストール日時は現在以前を指定してください。",
                details={"field": "electronic_certificate_installed_at"},
            )
        if self.activated_at is not None:
            raise DomainConflictError("適用済みの指定のインストール日時は変更できません。")
        return replace(
            self, electronic_certificate_installed_at=installed_at, recorded_at=recorded_at
        )

    def activate(self, recorded_at: AwareDatetime) -> InsuranceDesignation:
        """確認済みの新指定を適用する。"""
        if self.activated_at is not None:
            raise DomainConflictError("この保険薬局指定は適用済みです。")
        return replace(self, activated_at=recorded_at, recorded_at=recorded_at)

    def is_applicable_on(self, day: date) -> bool:
        """指定日に適用するコードかどうかを返す。"""
        return self.activated_at is not None and self.period.contains(day)
