"""店舗の有効期間と記録時点に基づく変更履歴。"""

from dataclasses import dataclass, replace
from datetime import UTC, date

from app.domain.foundation import AwareDatetime, EffectiveDateRange
from app.domain.store.entities import PharmacyStore
from app.domain.store.primitives import StoreEvidence
from app.domain.store.value_objects import StoreChangeKind

_NAME_CHANGE_KINDS = frozenset({StoreChangeKind.REGISTRATION, StoreChangeKind.NAME_CHANGE})
_STATUS_CHANGE_KINDS = frozenset({StoreChangeKind.REGISTRATION, StoreChangeKind.STATUS_CHANGE})
_SYSTEM_INPUT_KINDS = frozenset(
    {StoreChangeKind.REGISTRATION, StoreChangeKind.SYSTEM_INPUT_STATUS_CHANGE}
)


@dataclass(frozen=True, slots=True)
class StoreHistoryRecord:
    """一度の操作で確認された店舗情報と、その適用範囲を保持する。"""

    store: PharmacyStore
    period: EffectiveDateRange
    kind: StoreChangeKind
    evidence: StoreEvidence | None = None
    recorded_by: str | None = None

    @property
    def recorded_at(self) -> AwareDatetime:
        """この変更が記録された日時を返す。"""
        return self.store.updated_at


@dataclass(frozen=True, slots=True)
class StoreHistory:
    """追記順の記録から、指定日・記録時点で把握していた店舗情報を独立フィールド別に復元する。"""

    records: tuple[StoreHistoryRecord, ...]

    def append(self, record: StoreHistoryRecord) -> StoreHistory:
        """既存の記録を保持し、新しい記録を追加した履歴を返す。"""
        return StoreHistory((*self.records, record))

    def latest_status_change_date(self) -> date | None:
        """記録済みの営業状態変更（または登録）のうち最大の有効開始日を返す。"""
        dates = [r.period.valid_from for r in self.records if r.kind in _STATUS_CHANGE_KINDS]
        return max(dates) if dates else None

    def at(
        self, day: date, recorded_as_of: AwareDatetime | None = None
    ) -> StoreHistoryRecord | None:
        """業務上の指定日と記録の締切日時で、各独立フィールドを解決して店舗状態を復元する。"""
        cutoff = recorded_as_of.value.astimezone(UTC) if recorded_as_of is not None else None
        recorded = (
            tuple(r for r in self.records if r.recorded_at.value.astimezone(UTC) <= cutoff)
            if cutoff is not None
            else self.records
        )
        active = [(idx, r) for idx, r in enumerate(recorded) if r.period.contains(day)]
        if not active:
            return None

        def _pick(kinds: frozenset[StoreChangeKind]) -> tuple[int, StoreHistoryRecord]:
            candidates = [(idx, r) for idx, r in active if r.kind in kinds]
            if not candidates:
                return active[-1]
            return max(candidates, key=lambda pair: (pair[1].period.valid_from, pair[0]))

        name_idx, name_rec = _pick(_NAME_CHANGE_KINDS)
        status_idx, status_rec = _pick(_STATUS_CHANGE_KINDS)
        input_idx, input_rec = _pick(_SYSTEM_INPUT_KINDS)

        chosen = ((name_idx, name_rec), (status_idx, status_rec), (input_idx, input_rec))
        _, latest_rec = max(chosen, key=lambda pair: (pair[1].period.valid_from, pair[0]))

        max_updated_at = max(rec.store.updated_at for _, rec in chosen)
        composed_store = replace(
            name_rec.store,
            name=name_rec.store.name,
            business_status=status_rec.store.business_status,
            system_input_status=input_rec.store.system_input_status,
            updated_at=max_updated_at,
        )

        start = max(rec.period.valid_from for _, rec in chosen)
        end: date | None = None
        for _, rec in chosen:
            if rec.period.valid_to is not None:
                end = rec.period.valid_to if end is None else min(end, rec.period.valid_to)
        for rec in recorded:
            if rec.period.valid_from > day:
                end = rec.period.valid_from if end is None else min(end, rec.period.valid_from)

        return StoreHistoryRecord(
            store=composed_store,
            period=EffectiveDateRange(start, end),
            kind=latest_rec.kind,
            evidence=latest_rec.evidence,
            recorded_by=latest_rec.recorded_by,
        )

    def record_registration(
        self,
        store: PharmacyStore,
        *,
        effective_from: date,
        evidence: StoreEvidence | None = None,
        recorded_by: str | None = None,
    ) -> StoreHistory:
        """新規登録・過去取込の初期履歴を記録する。"""
        return self.append(
            StoreHistoryRecord(
                store=store,
                period=EffectiveDateRange(effective_from, None),
                kind=StoreChangeKind.REGISTRATION,
                evidence=evidence,
                recorded_by=recorded_by,
            )
        )

    def record_rename(
        self,
        updated_store: PharmacyStore,
        *,
        effective_date: date,
        evidence: StoreEvidence | None = None,
        recorded_by: str | None = None,
    ) -> StoreHistory:
        """名称変更の履歴を追記する。"""
        return self.append(
            StoreHistoryRecord(
                store=updated_store,
                period=EffectiveDateRange(effective_date, None),
                kind=StoreChangeKind.NAME_CHANGE,
                evidence=evidence,
                recorded_by=recorded_by,
            )
        )

    def record_business_status_change(
        self,
        updated_store: PharmacyStore,
        *,
        effective_date: date,
        evidence: StoreEvidence | None = None,
        recorded_by: str | None = None,
    ) -> StoreHistory:
        """営業状態変更の履歴を追記する。"""
        return self.append(
            StoreHistoryRecord(
                store=updated_store,
                period=EffectiveDateRange(effective_date, None),
                kind=StoreChangeKind.STATUS_CHANGE,
                evidence=evidence,
                recorded_by=recorded_by,
            )
        )

    def record_system_input_status_change(
        self,
        updated_store: PharmacyStore,
        *,
        effective_date: date,
        evidence: StoreEvidence | None = None,
        recorded_by: str | None = None,
    ) -> StoreHistory:
        """システム入力状態変更の履歴を追記する。"""
        return self.append(
            StoreHistoryRecord(
                store=updated_store,
                period=EffectiveDateRange(effective_date, None),
                kind=StoreChangeKind.SYSTEM_INPUT_STATUS_CHANGE,
                evidence=evidence,
                recorded_by=recorded_by,
            )
        )
