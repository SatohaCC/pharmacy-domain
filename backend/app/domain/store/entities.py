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
    StoreBusinessStatusChanged,
    StoreChangeEvent,
    StoreOperatorAssignmentRevision,
    StoreRegistered,
    StoreRenamed,
    StoreSnapshot,
    StoreSystemInputStatus,
    StoreSystemInputStatusChanged,
)


@dataclass(frozen=True, slots=True)
class PharmacyStore:
    """薬局店舗の集約ルート。変更イベント列と不変条件を単一境界で所有する。"""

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
                latest_status_date = ev.effective_date

    @property
    def created_at(self) -> AwareDatetime:
        """店舗の初回登録記録日時を返す。"""
        return self.events[0].recorded_at

    @property
    def updated_at(self) -> AwareDatetime:
        """最新イベントの記録日時を返す。"""
        return self.events[-1].recorded_at

    @property
    def registration_date(self) -> date:
        """店舗の登録開始日（効力日）を返す。"""
        return self.events[0].effective_date

    @property
    def latest_event(self) -> StoreChangeEvent:
        """最後に追記されたイベントを返す。"""
        return self.events[-1]

    @classmethod
    def register(
        cls,
        *,
        id: StoreId,
        name: StoreName,
        business_status: StoreBusinessStatus,
        system_input_status: StoreSystemInputStatus,
        effective_from: date,
        recorded_at: AwareDatetime,
        evidence: StoreEvidence | None = None,
        recorded_by: str | None = None,
    ) -> PharmacyStore:
        """初期状態ルールを検証して新しい店舗集約を生成する。"""
        return cls(
            id=id,
            events=(
                StoreRegistered(
                    name=name,
                    business_status=business_status,
                    system_input_status=system_input_status,
                    effective_date=effective_from,
                    recorded_at=recorded_at,
                    evidence=evidence,
                    recorded_by=recorded_by,
                ),
            ),
        )

    def snapshot_at(
        self, as_of: date, recorded_as_of: AwareDatetime | None = None
    ) -> StoreSnapshot | None:
        """指定日・指定記録時点で有効な店舗状態を独立フィールド別に解決して返す。"""
        cutoff = recorded_as_of.value.astimezone(UTC) if recorded_as_of is not None else None
        recorded = (
            tuple(ev for ev in self.events if ev.recorded_at.value.astimezone(UTC) <= cutoff)
            if cutoff is not None
            else self.events
        )
        if not recorded or as_of < recorded[0].effective_date:
            return None

        active = [(idx, ev) for idx, ev in enumerate(recorded) if ev.effective_date <= as_of]
        if not active:
            return None

        def _latest_for(
            event_types: tuple[type[StoreChangeEvent], ...],
        ) -> tuple[int, StoreChangeEvent]:
            candidates = [(idx, ev) for idx, ev in active if isinstance(ev, event_types)]
            return max(candidates, key=lambda pair: (pair[1].effective_date, pair[0]))

        name_idx, name_ev = _latest_for((StoreRegistered, StoreRenamed))
        status_idx, status_ev = _latest_for((StoreRegistered, StoreBusinessStatusChanged))
        input_idx, input_ev = _latest_for((StoreRegistered, StoreSystemInputStatusChanged))

        assert isinstance(name_ev, StoreRegistered | StoreRenamed)
        assert isinstance(status_ev, StoreRegistered | StoreBusinessStatusChanged)
        assert isinstance(input_ev, StoreRegistered | StoreSystemInputStatusChanged)

        chosen = ((name_idx, name_ev), (status_idx, status_ev), (input_idx, input_ev))
        _, latest_ev = max(chosen, key=lambda pair: (pair[1].effective_date, pair[0]))
        start = max(ev.effective_date for _, ev in chosen)
        later_dates = [ev.effective_date for ev in recorded if ev.effective_date > as_of]
        end = min(later_dates) if later_dates else None

        return StoreSnapshot(
            store_id=self.id,
            name=name_ev.name,
            business_status=status_ev.business_status,
            system_input_status=input_ev.system_input_status,
            period=EffectiveDateRange(start, end),
            created_at=recorded[0].recorded_at,
            updated_at=max(ev.recorded_at for _, ev in chosen),
            kind=latest_ev.kind,
            evidence=latest_ev.evidence,
            recorded_by=latest_ev.recorded_by,
        )

    def current_snapshot(self, today: date) -> StoreSnapshot:
        """基準日 today における現在スナップショットを返す（開始前登録時は登録日時点）。"""
        snap = self.snapshot_at(today) or self.snapshot_at(self.registration_date)
        assert snap is not None
        return snap

    def history_snapshots(self) -> tuple[StoreSnapshot, ...]:
        """各イベント記録時点の追記順スナップショット列を返す。"""
        result: list[StoreSnapshot] = []
        for ev in self.events:
            snap = self.snapshot_at(ev.effective_date, recorded_as_of=ev.recorded_at)
            assert snap is not None
            result.append(snap)
        return tuple(result)

    def _require_snapshot_on(self, effective_date: date) -> StoreSnapshot:
        base = self.snapshot_at(effective_date)
        if base is None:
            raise InvalidStoreUpdateError(
                "店舗の登録開始日より前の効力日は指定できません。",
                details={"field": "effective_date"},
            )
        return base

    def rename(
        self,
        name: StoreName,
        *,
        effective_date: date,
        recorded_at: AwareDatetime,
        evidence: StoreEvidence | None = None,
        recorded_by: str | None = None,
    ) -> PharmacyStore:
        """効力日時点の状態を検証し、名称変更イベントを追記した新しい集約を返す。"""
        base = self._require_snapshot_on(effective_date)
        if not base.business_status.allows_name_update:
            raise InvalidStoreUpdateError(
                "準備中止の店舗の名称は変更できません。",
                details={"business_status": base.business_status.value},
            )
        if name == base.name:
            raise InvalidStoreUpdateError(
                "変更後の店舗名が現在と同じです。",
                details={"field": "name"},
            )
        event = StoreRenamed(
            name=name,
            effective_date=effective_date,
            recorded_at=recorded_at,
            evidence=evidence,
            recorded_by=recorded_by,
        )
        return replace(self, events=(*self.events, event))

    def change_business_status(
        self,
        new_status: StoreBusinessStatus,
        *,
        effective_date: date,
        recorded_at: AwareDatetime,
        evidence: StoreEvidence | None = None,
        recorded_by: str | None = None,
    ) -> PharmacyStore:
        """営業状態を遷移させる。システム入力状態は独立に維持する。"""
        if effective_date < self.registration_date:
            raise InvalidStoreUpdateError(
                "店舗の登録開始日より前の効力日は指定できません。",
                details={"field": "effective_date"},
            )
        status_dates = [
            ev.effective_date for ev in self.events if isinstance(ev, StoreBusinessStatusChanged)
        ]
        if status_dates and effective_date < max(status_dates):
            raise InvalidStoreTransitionError(
                "記録済みの営業状態変更日より前の効力日へ遡及変更はできません。",
                details={"field": "effective_date"},
            )
        base = self._require_snapshot_on(effective_date)
        if new_status == base.business_status:
            raise InvalidStoreTransitionError(
                "現在と同じ営業状態へは変更できません。",
                details={"business_status": new_status.value},
            )
        if not base.business_status.can_transition_to(new_status):
            raise InvalidStoreTransitionError(
                "現在の営業状態から指定された状態へは遷移できません。",
                details={
                    "current_status": base.business_status.value,
                    "target_status": new_status.value,
                },
            )
        event = StoreBusinessStatusChanged(
            business_status=new_status,
            effective_date=effective_date,
            recorded_at=recorded_at,
            evidence=evidence,
            recorded_by=recorded_by,
        )
        return replace(self, events=(*self.events, event))

    def change_system_input_status(
        self,
        new_status: StoreSystemInputStatus,
        *,
        effective_date: date,
        recorded_at: AwareDatetime,
        evidence: StoreEvidence | None = None,
        recorded_by: str | None = None,
    ) -> PharmacyStore:
        """システム入力状態を変更する。営業状態とは独立に切り替えられる。"""
        base = self._require_snapshot_on(effective_date)
        if new_status == base.system_input_status:
            raise InvalidStoreTransitionError(
                "現在と同じシステム入力状態へは変更できません。",
                details={"system_input_status": new_status.value},
            )
        event = StoreSystemInputStatusChanged(
            system_input_status=new_status,
            effective_date=effective_date,
            recorded_at=recorded_at,
            evidence=evidence,
            recorded_by=recorded_by,
        )
        return replace(self, events=(*self.events, event))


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
