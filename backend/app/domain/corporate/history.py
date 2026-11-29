"""法人の追記履歴と時点投影。"""

from dataclasses import dataclass, replace
from datetime import UTC, date

from app.domain.corporate.entities import Corporation
from app.domain.corporate.exceptions import InvalidCorporationTransitionError
from app.domain.corporate.value_objects import (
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
class CorporationHistory:
    """履歴照会用に法人の改訂を記録順で保持する。"""

    corporation: Corporation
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
        if self.corporation.updated_at < self.corporation.created_at:
            raise DomainValidationError(
                "更新日時は作成日時以降の日時である必要があります。",
                details={"field": "updated_at"},
            )
        if first.recorded_at < self.corporation.created_at:
            raise DomainValidationError(
                "記録日時は作成日時以降の日時である必要があります。",
                details={"field": "recorded_at"},
            )
        if self.corporation.updated_at < self.revisions[-1].recorded_at:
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
        if self.corporation.category == CorporationCategory.INDIVIDUAL and any(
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
            if rev.surviving_corporation_id == self.corporation.id:
                raise DomainValidationError(
                    "同じ法人を合併先には指定できません。",
                    code="SELF_CORPORATION_MERGER",
                )
            if (
                rev.surviving_corporation_id is not None
                and rev.kind != CorporationChangeKind.MERGER
            ):
                raise DomainValidationError(
                    "存続法人は吸収合併による消滅時にのみ指定できます。",
                    details={"field": "surviving_corporation_id"},
                )
        if (
            not self.status.allows_usage_activation
            and self.corporation.usage_status == CorporationUsageStatus.ACTIVE
        ):
            raise InvalidCorporationTransitionError(
                "解散または吸収合併で消滅した法人のシステム利用は開始・再開できません。",
                details={
                    "status": self.status.value,
                    "usage_status": self.corporation.usage_status.value,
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

    def snapshot_at(
        self, as_of: date, recorded_as_of: AwareDatetime | None = None
    ) -> CorporationSnapshot | None:
        """指定された効力日・記録時点の法人状態を返す。"""
        return project_corporation_at(self.corporation, self.revisions, as_of, recorded_as_of)

    def history_snapshots(self) -> tuple[CorporationSnapshot, ...]:
        """記録順に各改訂を返す。"""
        return tuple(snapshot_for_revision(self.corporation, record) for record in self.revisions)


def project_current_corporation(
    corporation: Corporation, revisions: tuple[CorporationRevision, ...], today: date
) -> CorporationSnapshot:
    """現在の基本情報と存続・利用状態を合わせて返す。"""
    base = project_corporation_at(corporation, revisions, today)
    if base is None:
        base = snapshot_for_revision(corporation, revisions[-1])
    return replace(
        base,
        status=corporation.status,
        usage_status=corporation.usage_status,
        updated_at=corporation.updated_at,
    )


def snapshot_for_revision(
    corporation: Corporation,
    rev: CorporationRevision,
    *,
    period: EffectiveDateRange | None = None,
) -> CorporationSnapshot:
    """一件の改訂を履歴表示に変換する。"""
    return CorporationSnapshot(
        corporation_id=corporation.id,
        category=corporation.category,
        name=rev.name,
        representative_name=rev.representative_name,
        corporate_number=rev.corporate_number,
        address=rev.address,
        status=rev.status,
        usage_status=rev.usage_status,
        period=period or rev.period,
        created_at=corporation.created_at,
        updated_at=rev.recorded_at,
        recorded_at=rev.recorded_at,
        source_recorded_at=rev.recorded_at,
        kind=rev.kind,
        surviving_corporation_id=rev.surviving_corporation_id,
    )


def project_corporation_at(
    corporation: Corporation,
    revisions: tuple[CorporationRevision, ...],
    as_of: date,
    recorded_as_of: AwareDatetime | None = None,
) -> CorporationSnapshot | None:
    """業務上の指定日と記録の締切日時で状態を復元する。"""
    cutoff = recorded_as_of.value.astimezone(UTC) if recorded_as_of is not None else None
    recorded = (
        tuple(r for r in revisions if r.recorded_at.value.astimezone(UTC) <= cutoff)
        if cutoff is not None
        else revisions
    )
    status_change = next(
        (r for r in reversed(recorded) if r.kind.is_status_change),
        None,
    )
    profiles = tuple(r for r in recorded if not r.kind.is_status_change)
    for index in range(len(profiles) - 1, -1, -1):
        selected = profiles[index]
        if selected.period.contains(as_of):
            return _project(corporation, selected, profiles[index + 1 :], status_change, as_of)
    return None


def _project(
    corporation: Corporation,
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
                corporation_id=corporation.id,
                category=corporation.category,
                name=selected.name,
                representative_name=selected.representative_name,
                corporate_number=selected.corporate_number,
                address=selected.address,
                status=status_change.status,
                usage_status=status_change.usage_status,
                period=EffectiveDateRange(max(start, transition), end),
                created_at=corporation.created_at,
                updated_at=merged_time,
                recorded_at=merged_time,
                source_recorded_at=status_change.recorded_at,
                kind=status_change.kind,
                surviving_corporation_id=status_change.surviving_corporation_id,
            )
        end = transition if end is None else min(end, transition)

    return snapshot_for_revision(corporation, selected, period=EffectiveDateRange(start, end))
