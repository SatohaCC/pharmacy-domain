"""店舗の有効期間と記録時点に基づく変更履歴。"""

from dataclasses import dataclass, replace
from datetime import UTC, date

from app.domain.foundation import AwareDatetime, EffectiveDateRange
from app.domain.store.entities import PharmacyStore
from app.domain.store.primitives import StoreEvidence
from app.domain.store.value_objects import StoreChangeKind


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
    """追記順の記録から、指定日・記録時点で把握していた店舗情報を復元する。"""

    records: tuple[StoreHistoryRecord, ...]

    def append(self, record: StoreHistoryRecord) -> StoreHistory:
        """既存の記録を保持し、新しい記録を追加した履歴を返す。"""
        return StoreHistory((*self.records, record))

    def at(
        self, day: date, recorded_as_of: AwareDatetime | None = None
    ) -> StoreHistoryRecord | None:
        """業務上の指定日と記録の締切日時で店舗状態を復元する。"""
        cutoff = recorded_as_of.value.astimezone(UTC) if recorded_as_of is not None else None
        recorded = (
            tuple(r for r in self.records if r.recorded_at.value.astimezone(UTC) <= cutoff)
            if cutoff is not None
            else self.records
        )
        for index in range(len(recorded) - 1, -1, -1):
            selected = recorded[index]
            if selected.period.contains(day):
                return self._project(selected, recorded[index + 1 :], day)
        return None

    @staticmethod
    def _project(
        selected: StoreHistoryRecord,
        later_records: tuple[StoreHistoryRecord, ...],
        day: date,
    ) -> StoreHistoryRecord:
        start = selected.period.valid_from
        end = selected.period.valid_to
        for record in later_records:
            other = record.period
            if other.valid_from > day:
                end = other.valid_from if end is None else min(end, other.valid_from)
            elif other.valid_to is not None and other.valid_to <= day:
                start = max(start, other.valid_to)
        return replace(selected, period=EffectiveDateRange(start, end))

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
