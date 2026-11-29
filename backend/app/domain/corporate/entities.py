"""法人コンテキストの集約ルート（Aggregate Root）。"""

from dataclasses import dataclass, replace
from datetime import UTC, date

from app.domain.corporate.exceptions import (
    EmptyCorporationUpdateError,
    InvalidCorporationTransitionError,
    InvalidCorporationUpdateError,
    SelfCorporateRelationError,
)
from app.domain.corporate.identifiers import CorporateRelationId, CorporationId
from app.domain.corporate.primitives import (
    CorporateAddress,
    CorporateNumber,
    CorporationEvidence,
    CorporationName,
    RepresentativeName,
)
from app.domain.corporate.value_objects import (
    CorporateRelationRevision,
    CorporateRelationType,
    CorporationCategory,
    CorporationChangeKind,
    CorporationRevision,
    CorporationSnapshot,
    CorporationStatus,
    CorporationUsageStatus,
    status_change_kind_for,
)
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange


@dataclass(frozen=True, slots=True)
class Corporation:
    """法人集約ルート。履歴と不変条件を単一境界で所有する。"""

    id: CorporationId
    category: CorporationCategory
    created_at: AwareDatetime
    usage_status: CorporationUsageStatus
    updated_at: AwareDatetime
    revisions: tuple[CorporationRevision, ...]

    def __post_init__(self) -> None:
        if not self.revisions:
            raise DomainValidationError("法人には少なくとも1件の履歴記録が必要です。")
        first = self.revisions[0]
        if first.kind not in (CorporationChangeKind.REGISTRATION, CorporationChangeKind.LEGACY):
            raise DomainValidationError("法人履歴の先頭は登録または移行記録である必要があります。")
        if any(
            rev.kind in (CorporationChangeKind.REGISTRATION, CorporationChangeKind.LEGACY)
            for rev in self.revisions[1:]
        ):
            raise DomainValidationError("登録または移行記録は先頭以外の位置に含められません。")
        if self.updated_at < self.created_at:
            raise DomainValidationError(
                "更新日時は作成日時以降の日時である必要があります。",
                details={"field": "updated_at"},
            )
        if first.recorded_at < self.created_at:
            raise DomainValidationError(
                "記録日時は作成日時以降の日時である必要があります。",
                details={"field": "recorded_at"},
            )
        if self.updated_at < self.revisions[-1].recorded_at:
            raise DomainValidationError(
                "更新日時は最新履歴の記録日時以降である必要があります。",
                details={"field": "updated_at"},
            )
        if any(
            earlier.recorded_at.value.astimezone(UTC) >= later.recorded_at.value.astimezone(UTC)
            for earlier, later in zip(self.revisions, self.revisions[1:], strict=False)
        ):
            raise DomainValidationError(
                "記録日時は直前の記録より後の日時である必要があります。",
                details={"field": "recorded_at"},
            )
        if self.category == CorporationCategory.INDIVIDUAL and any(
            rev.corporate_number is not None for rev in self.revisions
        ):
            raise DomainValidationError(
                "個人区分では法人番号を設定できません。",
                details={"field": "corporate_number"},
            )
        status_changes = [rev for rev in self.revisions if rev.kind.is_status_change]
        if len(status_changes) > 1:
            raise InvalidCorporationTransitionError(
                "解散または合併消滅した法人の存続状態は変更できません。",
                details={
                    "current_status": status_changes[0].status.value,
                    "target_status": status_changes[1].status.value,
                },
            )
        if first.status.is_terminal and status_changes:
            raise InvalidCorporationTransitionError(
                "解散または合併消滅した法人の存続状態は変更できません。",
                details={
                    "current_status": first.status.value,
                    "target_status": status_changes[0].status.value,
                },
            )
        for sc in status_changes:
            if status_change_kind_for(sc.status) != sc.kind:
                raise InvalidCorporationTransitionError(
                    "存続状態と履歴操作種別が一致しません。",
                    details={"status": sc.status.value, "kind": sc.kind.value},
                )
        for rev in self.revisions:
            if rev.surviving_corporation_id == self.id:
                raise DomainValidationError(
                    "同じ法人を合併先には指定できません。",
                    code="SELF_CORPORATION_MERGER",
                )
            if rev.surviving_corporation_id is not None and (
                rev.kind != CorporationChangeKind.MERGER or rev.evidence is None
            ):
                raise DomainValidationError("存続法人を指定する合併には根拠が必要です。")
        if (
            not self.status.allows_usage_activation
            and self.usage_status == CorporationUsageStatus.ACTIVE
        ):
            raise InvalidCorporationTransitionError(
                "解散または吸収合併で消滅した法人のシステム利用は開始・再開できません。",
                details={
                    "status": self.status.value,
                    "usage_status": self.usage_status.value,
                },
            )

    @property
    def status(self) -> CorporationStatus:
        """現在の存続状態を返す。"""
        status_change = next(
            (rev for rev in reversed(self.revisions) if rev.kind.is_status_change),
            None,
        )
        return status_change.status if status_change is not None else self.revisions[0].status

    @property
    def latest_revision(self) -> CorporationRevision:
        """最後に追記された履歴記録を返す。"""
        return self.revisions[-1]

    @classmethod
    def register(
        cls,
        *,
        id: CorporationId,
        category: CorporationCategory,
        name: CorporationName,
        address: CorporateAddress,
        period: EffectiveDateRange,
        recorded_at: AwareDatetime,
        representative_name: RepresentativeName | None = None,
        corporate_number: CorporateNumber | None = None,
        usage_status: CorporationUsageStatus = CorporationUsageStatus.NOT_STARTED,
        evidence: CorporationEvidence | None = None,
        recorded_by: str | None = None,
    ) -> Corporation:
        """新規法人（または個人開設者）集約を生成する。"""
        return cls(
            id=id,
            category=category,
            created_at=recorded_at,
            usage_status=usage_status,
            updated_at=recorded_at,
            revisions=(
                CorporationRevision(
                    name=name,
                    representative_name=representative_name,
                    corporate_number=corporate_number,
                    address=address,
                    status=CorporationStatus.ACTIVE,
                    usage_status=usage_status,
                    period=period,
                    recorded_at=recorded_at,
                    kind=CorporationChangeKind.REGISTRATION,
                    evidence=evidence,
                    recorded_by=recorded_by,
                ),
            ),
        )

    def _to_snapshot(
        self,
        rev: CorporationRevision,
        *,
        period: EffectiveDateRange | None = None,
        updated_at: AwareDatetime | None = None,
        recorded_at: AwareDatetime | None = None,
    ) -> CorporationSnapshot:
        return CorporationSnapshot(
            corporation_id=self.id,
            category=self.category,
            name=rev.name,
            representative_name=rev.representative_name,
            corporate_number=rev.corporate_number,
            address=rev.address,
            status=rev.status,
            usage_status=rev.usage_status,
            period=period or rev.period,
            created_at=self.created_at,
            updated_at=updated_at or rev.recorded_at,
            recorded_at=recorded_at or rev.recorded_at,
            kind=rev.kind,
            evidence=rev.evidence,
            surviving_corporation_id=rev.surviving_corporation_id,
            recorded_by=rev.recorded_by,
        )

    def snapshot_at(
        self, as_of: date, recorded_as_of: AwareDatetime | None = None
    ) -> CorporationSnapshot | None:
        """業務上の指定日と記録の締切日時で状態を復元する。"""
        cutoff = recorded_as_of.value.astimezone(UTC) if recorded_as_of is not None else None
        recorded = (
            tuple(r for r in self.revisions if r.recorded_at.value.astimezone(UTC) <= cutoff)
            if cutoff is not None
            else self.revisions
        )
        status_change = next(
            (r for r in reversed(recorded) if r.kind.is_status_change),
            None,
        )
        profiles = tuple(r for r in recorded if not r.kind.is_status_change)
        for index in range(len(profiles) - 1, -1, -1):
            selected = profiles[index]
            if selected.period.contains(as_of):
                return self._project(selected, profiles[index + 1 :], status_change, as_of)
        return None

    def _project(
        self,
        selected: CorporationRevision,
        later_profiles: tuple[CorporationRevision, ...],
        status_change: CorporationRevision | None,
        day: date,
    ) -> CorporationSnapshot:
        start = selected.period.valid_from
        end = selected.period.valid_to
        for record in later_profiles:
            other = record.period
            if other.valid_from > day:
                end = other.valid_from if end is None else min(end, other.valid_from)
            elif other.valid_to is not None and other.valid_to <= day:
                start = max(start, other.valid_to)

        if status_change is not None:
            transition = status_change.period.valid_from
            if transition <= day:
                merged_time = max(selected.recorded_at, status_change.recorded_at)
                return CorporationSnapshot(
                    corporation_id=self.id,
                    category=self.category,
                    name=selected.name,
                    representative_name=selected.representative_name,
                    corporate_number=selected.corporate_number,
                    address=selected.address,
                    status=status_change.status,
                    usage_status=status_change.usage_status,
                    period=EffectiveDateRange(max(start, transition), end),
                    created_at=self.created_at,
                    updated_at=merged_time,
                    recorded_at=merged_time,
                    kind=status_change.kind,
                    evidence=status_change.evidence,
                    surviving_corporation_id=status_change.surviving_corporation_id,
                    recorded_by=status_change.recorded_by,
                )
            end = transition if end is None else min(end, transition)

        return self._to_snapshot(selected, period=EffectiveDateRange(start, end))

    def current_snapshot(self, today: date) -> CorporationSnapshot:
        """基準日 today における現在スナップショットを返す。"""
        base = self.snapshot_at(today) or self._to_snapshot(self.revisions[-1])
        return replace(
            base,
            status=self.status,
            usage_status=self.usage_status,
            updated_at=self.updated_at,
        )

    def history_snapshots(self) -> tuple[CorporationSnapshot, ...]:
        """各履歴記録のスナップショットを追記順に返す。"""
        return tuple(self._to_snapshot(rev) for rev in self.revisions)

    def ensure_profile_updatable(self) -> None:
        """現在の存続状態で通常の基本情報更新が可能かを検証する。"""
        if not self.status.allows_profile_update:
            raise InvalidCorporationUpdateError(
                "解散または合併消滅した法人の基本情報は変更できません。",
                details={"current_status": self.status.value},
            )

    def _validate_profile_mutation(
        self,
        *,
        corporate_number: CorporateNumber | None,
        clear_corporate_number: bool,
        recorded_at: AwareDatetime,
    ) -> None:
        if clear_corporate_number and corporate_number is not None:
            raise InvalidCorporationUpdateError(
                "法人番号の設定と解除を同時に指定できません。",
                details={"field": "corporate_number"},
            )
        if self.category == CorporationCategory.INDIVIDUAL and clear_corporate_number:
            raise InvalidCorporationUpdateError(
                "個人区分では法人番号を解除できません。",
                details={"field": "corporate_number"},
            )
        if recorded_at <= self.updated_at:
            raise DomainValidationError(
                "更新日時は現在の更新日時より後の日時である必要があります。",
                details={"field": "updated_at"},
            )

    def update_profile(
        self,
        *,
        effective_date: date,
        recorded_at: AwareDatetime,
        name: CorporationName | None = None,
        representative_name: RepresentativeName | None = None,
        address: CorporateAddress | None = None,
        corporate_number: CorporateNumber | None = None,
        clear_corporate_number: bool = False,
        valid_to: date | None = None,
        update_valid_to: bool = False,
        evidence: CorporationEvidence | None = None,
        recorded_by: str | None = None,
        use_current_usage_status: bool = False,
    ) -> Corporation:
        """基本情報（名称・代表者名・所在地・法人番号・有効終了日）を更新した集約を返す。"""
        self.ensure_profile_updatable()
        if (
            name is None
            and representative_name is None
            and address is None
            and corporate_number is None
            and not clear_corporate_number
            and not update_valid_to
        ):
            raise EmptyCorporationUpdateError()
        self._validate_profile_mutation(
            corporate_number=corporate_number,
            clear_corporate_number=clear_corporate_number,
            recorded_at=recorded_at,
        )
        old = self.snapshot_at(effective_date)
        if old is None:
            raise DomainValidationError("効力日が確認済みの法人情報より前です。")

        next_corporate_number = (
            None
            if clear_corporate_number
            else (corporate_number if corporate_number is not None else old.corporate_number)
        )
        next_valid_to = valid_to if update_valid_to else old.period.valid_to
        next_period = EffectiveDateRange(effective_date, next_valid_to)
        rev_usage_status = self.usage_status if use_current_usage_status else old.usage_status

        revision = CorporationRevision(
            name=name if name is not None else old.name,
            representative_name=(
                representative_name if representative_name is not None else old.representative_name
            ),
            corporate_number=next_corporate_number,
            address=address if address is not None else old.address,
            status=old.status,
            usage_status=rev_usage_status,
            period=next_period,
            recorded_at=recorded_at,
            kind=CorporationChangeKind.PROFILE,
            evidence=evidence,
            recorded_by=recorded_by,
        )
        return Corporation(
            id=self.id,
            category=self.category,
            created_at=self.created_at,
            usage_status=self.usage_status,
            updated_at=recorded_at,
            revisions=(*self.revisions, revision),
        )

    def correct_history(
        self,
        *,
        as_of: date,
        recorded_at: AwareDatetime,
        evidence: CorporationEvidence,
        name: CorporationName | None = None,
        representative_name: RepresentativeName | None = None,
        address: CorporateAddress | None = None,
        corporate_number: CorporateNumber | None = None,
        clear_corporate_number: bool = False,
        valid_from: date | None = None,
        valid_to: date | None = None,
        update_valid_to: bool = False,
        recorded_by: str | None = None,
    ) -> Corporation:
        """既に確認済みの基本情報・期間を、当時の存続状態を保って訂正する。"""
        if (
            name is None
            and representative_name is None
            and address is None
            and corporate_number is None
            and not clear_corporate_number
            and valid_from is None
            and not update_valid_to
        ):
            raise EmptyCorporationUpdateError()
        self._validate_profile_mutation(
            corporate_number=corporate_number,
            clear_corporate_number=clear_corporate_number,
            recorded_at=recorded_at,
        )
        old = self.snapshot_at(as_of)
        if old is None:
            raise DomainValidationError("効力日が確認済みの法人情報より前です。")

        next_corporate_number = (
            None
            if clear_corporate_number
            else (corporate_number if corporate_number is not None else old.corporate_number)
        )
        next_valid_from = valid_from if valid_from is not None else old.period.valid_from
        next_valid_to = valid_to if update_valid_to else old.period.valid_to
        next_period = EffectiveDateRange(next_valid_from, next_valid_to)

        revision = CorporationRevision(
            name=name if name is not None else old.name,
            representative_name=(
                representative_name if representative_name is not None else old.representative_name
            ),
            corporate_number=next_corporate_number,
            address=address if address is not None else old.address,
            status=old.status,
            usage_status=old.usage_status,
            period=next_period,
            recorded_at=recorded_at,
            kind=CorporationChangeKind.CORRECTION,
            evidence=evidence,
            recorded_by=recorded_by,
        )
        return Corporation(
            id=self.id,
            category=self.category,
            created_at=self.created_at,
            usage_status=self.usage_status,
            updated_at=recorded_at,
            revisions=(*self.revisions, revision),
        )

    def change_status(
        self,
        next_status: CorporationStatus,
        *,
        effective_date: date,
        recorded_at: AwareDatetime,
        evidence: CorporationEvidence | None = None,
        surviving_corporation_id: CorporationId | None = None,
        recorded_by: str | None = None,
    ) -> Corporation:
        """存続状態を遷移させた新しい Corporation を返す。"""
        if self.status == next_status:
            raise InvalidCorporationTransitionError(
                "指定された存続状態は現在と同じです。",
                details={
                    "current_status": self.status.value,
                    "target_status": next_status.value,
                },
            )
        if self.status.is_terminal:
            raise InvalidCorporationTransitionError(
                "解散または合併消滅した法人の存続状態は変更できません。",
                details={
                    "current_status": self.status.value,
                    "target_status": next_status.value,
                },
            )
        if recorded_at <= self.updated_at:
            raise DomainValidationError(
                "更新日時は現在の更新日時より後の日時である必要があります。",
                details={"field": "updated_at"},
            )
        baseline = self.snapshot_at(effective_date)
        if baseline is None:
            raise DomainValidationError("効力日が確認済みの法人情報より前です。")
        kind = status_change_kind_for(next_status)
        if kind is None:
            raise InvalidCorporationTransitionError(
                "指定された存続状態への遷移は履歴に記録できません。",
                details={"target_status": next_status.value},
            )

        next_usage_status = (
            CorporationUsageStatus.SUSPENDED if next_status.suspends_usage else self.usage_status
        )
        revision = CorporationRevision(
            name=baseline.name,
            representative_name=baseline.representative_name,
            corporate_number=baseline.corporate_number,
            address=baseline.address,
            status=next_status,
            usage_status=next_usage_status,
            period=EffectiveDateRange(effective_date),
            recorded_at=recorded_at,
            kind=kind,
            evidence=evidence,
            surviving_corporation_id=surviving_corporation_id,
            recorded_by=recorded_by,
        )
        return Corporation(
            id=self.id,
            category=self.category,
            created_at=self.created_at,
            usage_status=next_usage_status,
            updated_at=recorded_at,
            revisions=(*self.revisions, revision),
        )

    def change_usage_status(
        self,
        next_usage_status: CorporationUsageStatus,
        *,
        updated_at: AwareDatetime,
    ) -> Corporation:
        """システム利用状態を変更する。解散・合併消滅法人の利用開始・再開は不可。"""
        if (
            not self.status.allows_usage_activation
            and next_usage_status == CorporationUsageStatus.ACTIVE
        ):
            raise InvalidCorporationTransitionError(
                "解散または吸収合併で消滅した法人のシステム利用は開始・再開できません。",
                details={
                    "status": self.status.value,
                    "usage_status": next_usage_status.value,
                },
            )
        if updated_at < self.updated_at:
            raise DomainValidationError(
                "更新日時は現在の更新日時以降である必要があります。",
                details={"field": "updated_at"},
            )
        return replace(self, usage_status=next_usage_status, updated_at=updated_at)


@dataclass(frozen=True, slots=True)
class CorporateRelation:
    """法人間関係の両端・種別と追記型の改訂履歴を保持する集約。"""

    id: CorporateRelationId
    source_corporation_id: CorporationId
    target_corporation_id: CorporationId
    relation_type: CorporateRelationType
    revisions: tuple[CorporateRelationRevision, ...]

    def __post_init__(self) -> None:
        if self.source_corporation_id == self.target_corporation_id:
            raise SelfCorporateRelationError()
        if not self.revisions:
            raise DomainValidationError("法人間関係には少なくとも1件の記録が必要です。")
        if any(
            earlier.recorded_at.value.astimezone(UTC) >= later.recorded_at.value.astimezone(UTC)
            for earlier, later in zip(self.revisions, self.revisions[1:], strict=False)
        ):
            raise DomainValidationError(
                "記録日時は直前の記録より後の日時である必要があります。",
                details={"field": "recorded_at"},
            )

    @property
    def current(self) -> CorporateRelationRevision:
        """最新の適用期間・根拠・確認状態を返す。"""
        return self.revisions[-1]

    def revision_at(self, recorded_as_of: AwareDatetime) -> CorporateRelationRevision | None:
        """指定された記録日時までに把握していた改訂を返す。"""
        cutoff = recorded_as_of.value.astimezone(UTC)
        return next(
            (
                revision
                for revision in reversed(self.revisions)
                if revision.recorded_at.value.astimezone(UTC) <= cutoff
            ),
            None,
        )

    def correct(self, revision: CorporateRelationRevision) -> CorporateRelation:
        """訂正前の記録を保ったまま、訂正後の記録を追加する。"""
        return replace(self, revisions=(*self.revisions, revision))

    def end(
        self,
        *,
        end_date: date,
        recorded_at: AwareDatetime,
        recorded_by: str | None = None,
    ) -> CorporateRelation:
        """指定日で関係を終了し、それまでの記録を保持する。"""
        return self.correct(
            replace(
                self.current,
                period=self.current.period.close_at(end_date),
                recorded_at=recorded_at,
                recorded_by=recorded_by,
            )
        )
