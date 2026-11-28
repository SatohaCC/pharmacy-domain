"""店舗コンテキストのエンティティ。"""

from dataclasses import dataclass, replace
from datetime import date

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.exceptions import (
    InvalidStoreTransitionError,
    InvalidStoreUpdateError,
)
from app.domain.store.identifiers import (
    OperatorCorporationId,
    StoreId,
    StoreOperatorAssignmentId,
)
from app.domain.store.primitives import StoreEvidence, StoreName
from app.domain.store.value_objects import StoreBusinessStatus, StoreSystemInputStatus


@dataclass(frozen=True, slots=True)
class PharmacyStore:
    """薬局店舗エンティティ。営業状態とシステム入力状態を分離して管理する。"""

    id: StoreId
    name: StoreName
    business_status: StoreBusinessStatus
    system_input_status: StoreSystemInputStatus
    created_at: AwareDatetime
    updated_at: AwareDatetime

    def __post_init__(self) -> None:
        if self.updated_at < self.created_at:
            raise DomainValidationError(
                "更新日時は作成日時以降の日時である必要があります。",
                details={"field": "updated_at"},
            )

    @classmethod
    def create(
        cls,
        *,
        id: StoreId,
        name: StoreName,
        business_status: StoreBusinessStatus,
        system_input_status: StoreSystemInputStatus,
        created_at: AwareDatetime,
        updated_at: AwareDatetime | None = None,
    ) -> PharmacyStore:
        """初期状態ルールを検証して新しい店舗を生成する。"""
        if not business_status.is_allowed_initial:
            raise InvalidStoreTransitionError(
                "この営業状態では店舗を新規登録・取込できません。",
                details={"business_status": business_status.value},
            )
        return cls(
            id=id,
            name=name,
            business_status=business_status,
            system_input_status=system_input_status,
            created_at=created_at,
            updated_at=updated_at or created_at,
        )

    def rename(
        self,
        name: StoreName,
        *,
        updated_at: AwareDatetime,
    ) -> PharmacyStore:
        """店舗名を変更する。準備中止の店舗や同一名称への変更は不可。"""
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
        return replace(self, name=name, updated_at=updated_at)

    def change_business_status(
        self,
        new_status: StoreBusinessStatus,
        *,
        updated_at: AwareDatetime,
    ) -> PharmacyStore:
        """営業状態を遷移させる。システム入力状態は独立に維持する。"""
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
        return replace(self, business_status=new_status, updated_at=updated_at)

    def change_system_input_status(
        self,
        new_status: StoreSystemInputStatus,
        *,
        updated_at: AwareDatetime,
    ) -> PharmacyStore:
        """システム入力状態を変更する。営業状態とは独立に切り替えられる。"""
        if new_status == self.system_input_status:
            raise InvalidStoreTransitionError(
                "現在と同じシステム入力状態へは変更できません。",
                details={"system_input_status": new_status.value},
            )
        return replace(self, system_input_status=new_status, updated_at=updated_at)


@dataclass(frozen=True, slots=True)
class StoreOperatorAssignment:
    """店舗と開設者法人の関係履歴。半開区間 [valid_from, valid_to) で管理する。"""

    id: StoreOperatorAssignmentId
    store_id: StoreId
    operator_corporation_id: OperatorCorporationId
    period: EffectiveDateRange
    evidence: StoreEvidence | None
    recorded_at: AwareDatetime
    recorded_by: str | None = None

    def close_at(
        self,
        end_date: date,
        *,
        recorded_at: AwareDatetime,
        recorded_by: str | None = None,
        evidence: StoreEvidence | None = None,
    ) -> StoreOperatorAssignment:
        """指定日 end_date（当日を含まない）で現在の開設者関係を終了する。"""
        closed_period = self.period.close_at(end_date)
        return replace(
            self,
            period=closed_period,
            evidence=evidence if evidence is not None else self.evidence,
            recorded_at=recorded_at,
            recorded_by=recorded_by if recorded_by is not None else self.recorded_by,
        )
