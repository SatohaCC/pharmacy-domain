"""店舗コンテキストのエンティティ。"""

from dataclasses import dataclass, replace
from datetime import UTC, date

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
from app.domain.store.value_objects import (
    StoreBusinessStatus,
    StoreOperatorAssignmentRevision,
    StoreSystemInputStatus,
)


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
    """店舗と開設者法人の関係履歴。追記型の改訂履歴でバイテンポラル管理する。"""

    id: StoreOperatorAssignmentId
    store_id: StoreId
    operator_corporation_id: OperatorCorporationId
    revisions: tuple[StoreOperatorAssignmentRevision, ...]

    def __post_init__(self) -> None:
        if not self.revisions:
            raise DomainValidationError("開設者関係には少なくとも1件の記録が必要です。")
        if any(
            earlier.recorded_at.value.astimezone(UTC) >= later.recorded_at.value.astimezone(UTC)
            for earlier, later in zip(self.revisions, self.revisions[1:], strict=False)
        ):
            raise DomainValidationError(
                "記録日時は直前の記録より後の日時である必要があります。",
                details={"field": "recorded_at"},
            )

    @property
    def current(self) -> StoreOperatorAssignmentRevision:
        """最新の改訂を返す。"""
        return self.revisions[-1]

    @property
    def period(self) -> EffectiveDateRange:
        """最新改訂の有効期間を返す。"""
        return self.current.period

    @property
    def evidence(self) -> StoreEvidence | None:
        """最新改訂の根拠メモを返す。"""
        return self.current.evidence

    @property
    def recorded_at(self) -> AwareDatetime:
        """最新改訂の記録日時を返す。"""
        return self.current.recorded_at

    @property
    def recorded_by(self) -> str | None:
        """最新改訂の記録者 ID を返す。"""
        return self.current.recorded_by

    def revision_at(
        self, recorded_as_of: AwareDatetime | None = None
    ) -> StoreOperatorAssignmentRevision | None:
        """指定された記録日時までに把握していた改訂を返す。"""
        if recorded_as_of is None:
            return self.current
        cutoff = recorded_as_of.value.astimezone(UTC)
        return next(
            (
                revision
                for revision in reversed(self.revisions)
                if revision.recorded_at.value.astimezone(UTC) <= cutoff
            ),
            None,
        )

    def close_at(
        self,
        end_date: date,
        *,
        recorded_at: AwareDatetime,
        recorded_by: str | None = None,
        evidence: StoreEvidence | None = None,
    ) -> StoreOperatorAssignment:
        """指定日 end_date（当日を含まない）で終了する改訂を追記して返す。"""
        closed_period = self.current.period.close_at(end_date)
        next_revision = StoreOperatorAssignmentRevision(
            period=closed_period,
            evidence=evidence if evidence is not None else self.current.evidence,
            recorded_at=recorded_at,
            recorded_by=recorded_by if recorded_by is not None else self.current.recorded_by,
        )
        return replace(self, revisions=(*self.revisions, next_revision))
