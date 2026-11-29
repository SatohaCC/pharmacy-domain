"""薬局店舗の現在状態と変更ルール。"""

from dataclasses import dataclass
from datetime import date

from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.exceptions import (
    InvalidStoreTransitionError,
    InvalidStoreUpdateError,
)
from app.domain.store.identifiers import StoreId
from app.domain.store.primitives import validate_store_name
from app.domain.store.value_objects import (
    StoreBusinessStatus,
    StoreBusinessStatusChanged,
    StoreCorporationChanged,
    StoreRegistered,
    StoreRenamed,
    StoreSystemInputStatus,
    StoreSystemInputStatusChanged,
)


@dataclass(frozen=True, slots=True)
class PharmacyStore:
    """基準日時点の店舗。更新操作は検証済みの変更イベントを返す。"""

    id: StoreId
    name: str
    corporation_id: CorporationId
    business_status: StoreBusinessStatus
    system_input_status: StoreSystemInputStatus
    created_at: AwareDatetime
    updated_at: AwareDatetime

    def __post_init__(self) -> None:
        validate_store_name(self.name)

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
        self, name: str, *, effective_date: date, recorded_at: AwareDatetime
    ) -> StoreRenamed:
        """効力日時点の営業状態と店舗名を確認して改称する。"""
        event = StoreRenamed(name, effective_date, recorded_at)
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
        return event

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
        if new_status == self.business_status:
            raise InvalidStoreTransitionError(
                "現在と同じ営業状態へは変更できません。",
                details={"business_status": new_status.value},
            )
        if not self.business_status.can_transition_to(new_status):
            raise InvalidStoreTransitionError(
                "現在の営業状態から指定された状態へは遷移できません。",
                details={
                    "current_status": self.business_status.value,
                    "target_status": new_status.value,
                },
            )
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
