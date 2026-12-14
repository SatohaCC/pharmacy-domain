"""店舗の追記履歴から指定時点の状態を復元する。"""

from dataclasses import dataclass, field, replace
from datetime import UTC, date, timedelta

from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.exceptions import (
    InvalidStoreTransitionError,
    InvalidStoreUpdateError,
)
from app.domain.store.identifiers import PharmacyRecognitionId, PublicProgramDesignationId, StoreId
from app.domain.store.primitives import (
    InsurancePharmacyCode,
    PharmacyRecognitionAuthority,
    PublicProgramAuthority,
    PublicProgramDesignationNumber,
    StoreAddress,
    StoreBrandName,
    StoreBuildingSection,
)
from app.domain.store.value_objects import (
    FacilityLicenseKind,
    GeoCoordinates,
    PharmacyRecognitionKind,
    PharmacyRecognitionStatus,
    PublicProgramKind,
    StoreBusinessStatusChanged,
    StoreChangeEvent,
    StoreContact,
    StoreCorporationChanged,
    StoreCorporationPeriod,
    StoreLocationCompliance,
    StorePostings,
    StoreRegistered,
    StoreRenamed,
    StoreSchedule,
    StoreSnapshot,
    StoreSystemInputStatusChanged,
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


def _ensure_recorded_after(previous: AwareDatetime, current: AwareDatetime) -> None:
    if current.value.astimezone(UTC) <= previous.value.astimezone(UTC):
        raise DomainValidationError(
            "記録日時は直前の記録より後の日時である必要があります。",
            details={"field": "recorded_at"},
        )


@dataclass(frozen=True, slots=True)
class StoreLocation:
    """店舗の所在地・設備・確認事項を適用期間付きで記録する。"""

    id: str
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
    """店舗で使う屋号と適用期間を記録する。"""

    id: str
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


@dataclass(frozen=True, slots=True)
class FacilityLicense:
    """一つの店舗に紐づく許可世代の指定記録時点での状態。"""

    id: str
    store_id: StoreId
    kind: FacilityLicenseKind
    holder: str
    issuer: str
    number: str
    period: EffectiveDateRange
    expires_on: date | None
    confirmed: bool
    recorded_at: AwareDatetime
    predecessor_id: str | None = None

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

    id: str
    store_id: StoreId
    corporation_id: CorporationId
    code: InsurancePharmacyCode
    designated_on: date
    period: EffectiveDateRange
    recorded_at: AwareDatetime
    predecessor_id: str | None = None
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


@dataclass(frozen=True, slots=True)
class PublicProgramDesignation:
    """店舗に対する公費負担医療・労災・介護保険等の指定の改訂を表す。"""

    id: PublicProgramDesignationId
    store_id: StoreId
    corporation_id: CorporationId
    kind: PublicProgramKind
    number: PublicProgramDesignationNumber
    authority: PublicProgramAuthority
    period: EffectiveDateRange
    confirmed: bool
    recorded_at: AwareDatetime
    predecessor_id: PublicProgramDesignationId | None = None

    def __post_init__(self) -> None:
        if type(self.confirmed) is not bool:
            raise DomainValidationError(
                "確認状態は真偽値で指定してください。", details={"field": "confirmed"}
            )
        if self.predecessor_id is not None and self.predecessor_id == self.id:
            raise DomainValidationError(
                "同じ指定を更新元に指定できません。", details={"field": "predecessor_id"}
            )

    def is_valid_on(self, as_of: date) -> bool:
        """対象日が指定の適用期間内かを判定する。"""
        return self.period.contains(as_of)

    def is_effective_on(self, as_of: date) -> bool:
        """対象日が確認済みで適用期間内の有効な指定かを判定する。"""
        return self.confirmed and self.period.contains(as_of)

    def supersede_with(self, successor: PublicProgramDesignation) -> PublicProgramDesignation:
        """同一店舗・同一制度の後継指定で旧指定の適用を終了する。"""
        switch_date = successor.period.valid_from
        if (
            successor.predecessor_id != self.id
            or successor.store_id != self.store_id
            or successor.kind is not self.kind
            or switch_date <= self.period.valid_from
        ):
            raise DomainValidationError(
                "更新元は同一店舗・同一制度の先行する指定を指定してください。",
                details={"field": "predecessor_id"},
            )
        if not self.period.contains(switch_date):
            return self
        return replace(
            self, period=self.period.close_at(switch_date), recorded_at=successor.recorded_at
        )


@dataclass(frozen=True, slots=True)
class PharmacyRecognition:
    """店舗に対する薬局認定（地域連携薬局等）の改訂を表す。

    更新申請中（application_pending）と認定確認済み（confirmed）を状態として分離し、
    申請中の段階では認定として有効に扱わない。根拠は認定機関と改訂のevidenceで示す。
    """

    id: PharmacyRecognitionId
    store_id: StoreId
    corporation_id: CorporationId
    kind: PharmacyRecognitionKind
    authority: PharmacyRecognitionAuthority
    period: EffectiveDateRange
    status: PharmacyRecognitionStatus
    recorded_at: AwareDatetime
    predecessor_id: PharmacyRecognitionId | None = None

    def __post_init__(self) -> None:
        if self.predecessor_id is not None and self.predecessor_id == self.id:
            raise DomainValidationError(
                "同じ薬局認定を更新元に指定できません。", details={"field": "predecessor_id"}
            )

    def is_valid_on(self, as_of: date) -> bool:
        """対象日が認定の認定期間内かを判定する。"""
        return self.period.contains(as_of)

    def is_effective_at(self, as_of: date) -> bool:
        """対象日に認定として有効かを判定する。申請中・失効は期間内でも有効に扱わない。"""
        return self.status.is_effective and self.period.contains(as_of)

    def supersede_with(self, successor: PharmacyRecognition) -> PharmacyRecognition:
        """同一店舗・同一認定区分の後継認定で旧認定の適用を終了する。"""
        switch_date = successor.period.valid_from
        if (
            successor.predecessor_id != self.id
            or successor.store_id != self.store_id
            or successor.kind is not self.kind
            or switch_date <= self.period.valid_from
        ):
            raise DomainValidationError(
                "更新元は同一店舗・同一認定区分の先行する薬局認定を指定してください。",
                details={"field": "predecessor_id"},
            )
        if not self.period.contains(switch_date):
            return self
        return replace(
            self, period=self.period.close_at(switch_date), recorded_at=successor.recorded_at
        )
