"""SQLAlchemy を用いた StoreRepository / StoreOperatorAssignmentRepository 実装。"""

from datetime import UTC, date, datetime

from sqlalchemy import Connection, RowMapping, insert, select, update

from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import PharmacyStore, StoreOperatorAssignment
from app.domain.store.exceptions import StoreNotFoundError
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
    StoreChangeKind,
    StoreOperatorAssignmentRevision,
    StoreRegistered,
    StoreRenamed,
    StoreSystemInputStatus,
    StoreSystemInputStatusChanged,
)
from app.infrastructure.persistence.database import (
    corporations_table,
    store_events_table,
    store_operator_assignment_revisions_table,
    store_operator_assignments_table,
    stores_table,
)


def _stored_time(value: AwareDatetime) -> str:
    return value.value.astimezone(UTC).isoformat(timespec="microseconds")


def _parse_iso_utc(raw: str) -> AwareDatetime:
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        return AwareDatetime(parsed.replace(tzinfo=UTC))
    return AwareDatetime(parsed)


def row_to_store_event(row: RowMapping) -> StoreChangeEvent:
    """DB 行から StoreChangeEvent を復元する。"""
    kind = StoreChangeKind(str(row["kind"]))
    effective_date: date = row["effective_date"]
    recorded_at = _parse_iso_utc(str(row["recorded_at"]))
    raw_evidence = row["evidence"]
    evidence = StoreEvidence(str(raw_evidence)) if raw_evidence is not None else None
    raw_recorded_by = row["recorded_by"]
    recorded_by = str(raw_recorded_by) if raw_recorded_by is not None else None

    if kind == StoreChangeKind.REGISTRATION:
        return StoreRegistered(
            name=StoreName(str(row["name"])),
            business_status=StoreBusinessStatus(str(row["business_status"])),
            system_input_status=StoreSystemInputStatus(str(row["system_input_status"])),
            effective_date=effective_date,
            recorded_at=recorded_at,
            evidence=evidence,
            recorded_by=recorded_by,
        )
    if kind == StoreChangeKind.NAME_CHANGE:
        return StoreRenamed(
            name=StoreName(str(row["name"])),
            effective_date=effective_date,
            recorded_at=recorded_at,
            evidence=evidence,
            recorded_by=recorded_by,
        )
    if kind == StoreChangeKind.STATUS_CHANGE:
        return StoreBusinessStatusChanged(
            business_status=StoreBusinessStatus(str(row["business_status"])),
            effective_date=effective_date,
            recorded_at=recorded_at,
            evidence=evidence,
            recorded_by=recorded_by,
        )
    return StoreSystemInputStatusChanged(
        system_input_status=StoreSystemInputStatus(str(row["system_input_status"])),
        effective_date=effective_date,
        recorded_at=recorded_at,
        evidence=evidence,
        recorded_by=recorded_by,
    )


def _row_to_revision(row: RowMapping) -> StoreOperatorAssignmentRevision:
    evidence = row["evidence"]
    recorded_by = row["recorded_by"]
    return StoreOperatorAssignmentRevision(
        period=EffectiveDateRange(row["valid_from"], row["valid_to"]),
        evidence=StoreEvidence(str(evidence)) if evidence is not None else None,
        recorded_at=_parse_iso_utc(str(row["recorded_at"])),
        recorded_by=str(recorded_by) if recorded_by is not None else None,
    )


def group_rows_to_operator_assignments(
    rows: list[RowMapping],
) -> tuple[StoreOperatorAssignment, ...]:
    """JOIN された開設者関係＋改訂行の列から StoreOperatorAssignment 群を組み立てる。"""
    headers: dict[str, RowMapping] = {}
    revisions_by_id: dict[str, list[StoreOperatorAssignmentRevision]] = {}
    for row in rows:
        aid = str(row["id"])
        headers.setdefault(aid, row)
        revisions_by_id.setdefault(aid, []).append(_row_to_revision(row))

    assignments = [
        StoreOperatorAssignment(
            id=StoreOperatorAssignmentId(aid),
            store_id=StoreId(str(headers[aid]["store_id"])),
            operator_corporation_id=OperatorCorporationId(
                str(headers[aid]["operator_corporation_id"])
            ),
            revisions=tuple(revs),
        )
        for aid, revs in revisions_by_id.items()
    ]
    assignments.sort(key=lambda a: (a.period.valid_from, a.recorded_at))
    return tuple(assignments)


class SqlAlchemyStoreRepository:
    """単一トランザクション接続上で店舗集約と変更イベント列を永続化するリポジトリ。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def _insert_event(self, store_id: StoreId, event: StoreChangeEvent) -> None:
        name = event.name.value if isinstance(event, StoreRegistered | StoreRenamed) else None
        business_status = (
            event.business_status.value
            if isinstance(event, StoreRegistered | StoreBusinessStatusChanged)
            else None
        )
        system_input_status = (
            event.system_input_status.value
            if isinstance(event, StoreRegistered | StoreSystemInputStatusChanged)
            else None
        )
        self._connection.execute(
            insert(store_events_table).values(
                store_id=store_id.value,
                kind=event.kind.value,
                effective_date=event.effective_date,
                name=name,
                business_status=business_status,
                system_input_status=system_input_status,
                evidence=event.evidence.value if event.evidence is not None else None,
                recorded_at=_stored_time(event.recorded_at),
                recorded_by=event.recorded_by,
            )
        )

    def add(self, store: PharmacyStore, *, as_of_today: date) -> None:
        """新規店舗の現在投影と全イベントを挿入する。"""
        snap = store.current_snapshot(as_of_today)
        self._connection.execute(
            insert(stores_table).values(
                id=store.id.value,
                name=snap.name.value,
                business_status=snap.business_status.value,
                system_input_status=snap.system_input_status.value,
                created_at=_stored_time(store.created_at),
                updated_at=_stored_time(store.updated_at),
            )
        )
        for event in store.events:
            self._insert_event(store.id, event)

    def get(self, store_id: StoreId) -> PharmacyStore | None:
        """ID に一致する店舗集約をイベント履歴から復元する。"""
        stmt = (
            select(store_events_table)
            .where(store_events_table.c.store_id == store_id.value)
            .order_by(store_events_table.c.sequence)
        )
        rows = list(self._connection.execute(stmt).mappings())
        if not rows:
            return None
        events = tuple(row_to_store_event(row) for row in rows)
        return PharmacyStore(id=store_id, events=events)

    def save(self, store: PharmacyStore, *, as_of_today: date) -> None:
        """現在投影を更新し、末尾に追記された最新イベントを保存する。"""
        snap = store.current_snapshot(as_of_today)
        stmt = (
            update(stores_table)
            .where(stores_table.c.id == store.id.value)
            .values(
                name=snap.name.value,
                business_status=snap.business_status.value,
                system_input_status=snap.system_input_status.value,
                updated_at=_stored_time(store.updated_at),
            )
        )
        result = self._connection.execute(stmt)
        if result.rowcount == 0:
            raise StoreNotFoundError(store.id.value)
        self._insert_event(store.id, store.latest_event)


class SqlAlchemyStoreOperatorAssignmentRepository:
    """単一トランザクション接続上で開設者関係と追記型改訂を永続化するリポジトリ。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def add(self, assignment: StoreOperatorAssignment) -> None:
        """開設者関係と初期改訂を挿入する。"""
        self._connection.execute(
            insert(store_operator_assignments_table).values(
                id=assignment.id.value,
                store_id=assignment.store_id.value,
                operator_corporation_id=assignment.operator_corporation_id.value,
            )
        )
        for revision in assignment.revisions:
            self.append_revision(assignment.id, revision)

    def append_revision(
        self,
        assignment_id: StoreOperatorAssignmentId,
        revision: StoreOperatorAssignmentRevision,
    ) -> None:
        """既存の開設者関係に改訂行を追記する。"""
        self._connection.execute(
            insert(store_operator_assignment_revisions_table).values(
                assignment_id=assignment_id.value,
                recorded_at=_stored_time(revision.recorded_at),
                valid_from=revision.period.valid_from,
                valid_to=revision.period.valid_to,
                evidence=revision.evidence.value if revision.evidence is not None else None,
                recorded_by=revision.recorded_by,
            )
        )

    def list_by_store(self, store_id: StoreId) -> tuple[StoreOperatorAssignment, ...]:
        """店舗に紐づく開設者関係の全改訂履歴を復元して返す。"""
        a = store_operator_assignments_table
        r = store_operator_assignment_revisions_table
        stmt = (
            select(a, r.c.recorded_at, r.c.valid_from, r.c.valid_to, r.c.evidence, r.c.recorded_by)
            .join(r, r.c.assignment_id == a.c.id)
            .where(a.c.store_id == store_id.value)
            .order_by(a.c.id, r.c.recorded_at)
        )
        return group_rows_to_operator_assignments(list(self._connection.execute(stmt).mappings()))

    def find_active_on(self, store_id: StoreId, as_of: date) -> StoreOperatorAssignment | None:
        """指定日時点で有効な開設者関係を返す。"""
        matching = [item for item in self.list_by_store(store_id) if item.period.contains(as_of)]
        return matching[-1] if matching else None


class SqlAlchemyOperatorCorporationLookup:
    """同一接続上で開設者法人の存続状態を照会する実装。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def get_status(self, corporation_id: str) -> str | None:
        """法人が存在すれば存続状態文字列、存在しなければ None を返す。"""
        stmt = select(corporations_table.c.status).where(corporations_table.c.id == corporation_id)
        row = self._connection.execute(stmt).first()
        return str(row[0]) if row is not None else None
