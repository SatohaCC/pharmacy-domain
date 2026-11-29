"""SQLAlchemy を用いた StoreRepository / OperatorCorporationLookup 実装。"""

from dataclasses import replace
from datetime import UTC, date, datetime

from sqlalchemy import Connection, RowMapping, func, insert, select, update

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import PharmacyStore
from app.domain.store.exceptions import StoreNotFoundError
from app.domain.store.history import StoreHistory, project_store_snapshot
from app.domain.store.identifiers import StoreId
from app.domain.store.primitives import StoreName
from app.domain.store.value_objects import (
    StoreBusinessStatus,
    StoreBusinessStatusChanged,
    StoreChangeEvent,
    StoreChangeKind,
    StoreCorporationChanged,
    StoreRegistered,
    StoreRenamed,
    StoreSnapshot,
    StoreSystemInputStatus,
    StoreSystemInputStatusChanged,
    StoreUpdateEvent,
)
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.database import (
    corporations_table,
    store_events_table,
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

    if kind == StoreChangeKind.REGISTRATION:
        return StoreRegistered(
            name=StoreName(str(row["name"])),
            corporation_id=CorporationId(str(row["corporation_id"])),
            business_status=StoreBusinessStatus(str(row["business_status"])),
            system_input_status=StoreSystemInputStatus(str(row["system_input_status"])),
            effective_date=effective_date,
            recorded_at=recorded_at,
        )
    if kind == StoreChangeKind.NAME_CHANGE:
        return StoreRenamed(
            name=StoreName(str(row["name"])),
            effective_date=effective_date,
            recorded_at=recorded_at,
        )
    if kind == StoreChangeKind.STATUS_CHANGE:
        return StoreBusinessStatusChanged(
            business_status=StoreBusinessStatus(str(row["business_status"])),
            effective_date=effective_date,
            recorded_at=recorded_at,
        )
    if kind == StoreChangeKind.CORPORATION_CHANGE:
        return StoreCorporationChanged(
            corporation_id=CorporationId(str(row["corporation_id"])),
            effective_date=effective_date,
            recorded_at=recorded_at,
        )
    return StoreSystemInputStatusChanged(
        system_input_status=StoreSystemInputStatus(str(row["system_input_status"])),
        effective_date=effective_date,
        recorded_at=recorded_at,
    )


def _row_to_audit(row: RowMapping) -> tuple[datetime, AuditMetadata]:
    raw_evidence = row["evidence"]
    raw_recorded_by = row["recorded_by"]
    recorded_at = _parse_iso_utc(str(row["recorded_at"])).value.astimezone(UTC)
    return recorded_at, AuditMetadata(
        evidence=str(raw_evidence) if raw_evidence is not None else None,
        recorded_by=str(raw_recorded_by) if raw_recorded_by is not None else None,
    )


class SqlAlchemyStoreRepository:
    """単一トランザクション上で店舗の現在投影と履歴を保存する。"""

    def __init__(
        self,
        connection: Connection,
        audit_context: AuditContext | None = None,
    ) -> None:
        self._connection = connection
        self._audit_context = audit_context or AuditContext()

    def _insert_event(self, store_id: StoreId, event: StoreChangeEvent) -> None:
        name = event.name.value if isinstance(event, StoreRegistered | StoreRenamed) else None
        corporation_id = (
            event.corporation_id.value
            if isinstance(event, StoreRegistered | StoreCorporationChanged)
            else None
        )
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
        audit = self._audit_context.current
        self._connection.execute(
            insert(store_events_table).values(
                store_id=store_id.value,
                kind=event.kind.value,
                effective_date=event.effective_date,
                name=name,
                corporation_id=corporation_id,
                business_status=business_status,
                system_input_status=system_input_status,
                evidence=audit.evidence,
                recorded_at=_stored_time(event.recorded_at),
                recorded_by=audit.recorded_by,
            )
        )

    def add(self, store_id: StoreId, event: StoreRegistered) -> StoreSnapshot:
        """店舗の現在投影と初回イベントを保存する。"""
        self._connection.execute(
            insert(stores_table).values(
                id=store_id.value,
                corporation_id=event.corporation_id.value,
                name=event.name.value,
                business_status=event.business_status.value,
                system_input_status=event.system_input_status.value,
                created_at=_stored_time(event.recorded_at),
                updated_at=_stored_time(event.recorded_at),
            )
        )
        self._insert_event(store_id, event)
        return StoreSnapshot(
            store_id=store_id,
            corporation_id=event.corporation_id,
            name=event.name,
            business_status=event.business_status,
            system_input_status=event.system_input_status,
            period=EffectiveDateRange(event.effective_date),
            created_at=event.recorded_at,
            updated_at=event.recorded_at,
            event_recorded_at=event.recorded_at,
            kind=event.kind,
        )

    def get(self, store_id: StoreId) -> PharmacyStore | None:
        """現在投影の一行から店舗を復元する。"""
        stmt = select(stores_table).where(stores_table.c.id == store_id.value)
        row = self._connection.execute(stmt).mappings().first()
        if row is None:
            return None
        return PharmacyStore(
            id=store_id,
            name=StoreName(str(row["name"])),
            corporation_id=CorporationId(str(row["corporation_id"])),
            business_status=StoreBusinessStatus(str(row["business_status"])),
            system_input_status=StoreSystemInputStatus(str(row["system_input_status"])),
            created_at=_parse_iso_utc(str(row["created_at"])),
            updated_at=_parse_iso_utc(str(row["updated_at"])),
        )

    def _snapshot_at(self, store_id: StoreId, as_of: date) -> StoreSnapshot | None:
        events = store_events_table.c
        event_for_store = events.store_id == store_id.value
        active = select(events.sequence).where(event_for_store, events.effective_date <= as_of)
        # 効力日が同じ場合は最後に記録された変更が有効になる。
        latest_per_kind = [
            active.where(events.kind == kind.value)
            .order_by(events.effective_date.desc(), events.sequence.desc())
            .limit(1)
            .scalar_subquery()
            for kind in StoreChangeKind
        ]
        next_event = (
            select(events.sequence)
            .where(event_for_store, events.effective_date > as_of)
            .order_by(events.effective_date, events.sequence)
            .limit(1)
            .scalar_subquery()
        )
        stmt = (
            select(store_events_table)
            .where(events.sequence.in_([*latest_per_kind, next_event]))
            .order_by(events.sequence)
        )
        rows = self._connection.execute(stmt).mappings()
        selected = tuple(row_to_store_event(row) for row in rows)
        return project_store_snapshot(store_id, selected, as_of)

    def get_at(self, store_id: StoreId, as_of: date) -> PharmacyStore | None:
        """効力日時点の店舗を必要なイベントから復元する。"""
        snapshot = self._snapshot_at(store_id, as_of)
        if snapshot is None:
            return None
        return PharmacyStore(
            id=store_id,
            name=snapshot.name,
            corporation_id=snapshot.corporation_id,
            business_status=snapshot.business_status,
            system_input_status=snapshot.system_input_status,
            created_at=snapshot.created_at,
            updated_at=snapshot.updated_at,
        )

    def latest_effective_date(self, store_id: StoreId, kind: StoreChangeKind) -> date:
        """登録または指定した変更種別の最新効力日を返す。"""
        events = store_events_table.c
        stmt = select(func.max(events.effective_date, type_=events.effective_date.type)).where(
            events.store_id == store_id.value,
            events.kind.in_((StoreChangeKind.REGISTRATION.value, kind.value)),
        )
        latest: date | None = self._connection.execute(stmt).scalar_one()
        if latest is None:
            raise StoreNotFoundError(store_id.value)
        return latest

    def save(
        self, store_id: StoreId, event: StoreUpdateEvent, *, as_of_today: date
    ) -> StoreSnapshot:
        """ロック済みの同一トランザクションで変更を追記して現在投影を更新する。"""
        self._insert_event(store_id, event)
        snapshot = self._snapshot_at(store_id, as_of_today)
        if snapshot is None:
            raise StoreNotFoundError(store_id.value)
        self._connection.execute(
            update(stores_table)
            .where(stores_table.c.id == store_id.value)
            .values(
                corporation_id=snapshot.corporation_id.value,
                name=snapshot.name.value,
                business_status=snapshot.business_status.value,
                system_input_status=snapshot.system_input_status.value,
                updated_at=_stored_time(event.recorded_at),
            )
        )
        return replace(snapshot, updated_at=event.recorded_at)


def load_store_history(
    connection: Connection, store_id: StoreId
) -> AuditedAggregate[StoreHistory] | None:
    """履歴照会用に店舗イベント列と監査メタデータを読み込む。"""
    stmt = (
        select(store_events_table)
        .where(store_events_table.c.store_id == store_id.value)
        .order_by(store_events_table.c.sequence)
    )
    rows = connection.execute(stmt).mappings().all()
    if not rows:
        return None
    events = tuple(row_to_store_event(row) for row in rows)
    return AuditedAggregate(
        aggregate=StoreHistory(id=store_id, events=events),
        audit_by_recorded_at=dict(_row_to_audit(row) for row in rows),
    )


class SqlAlchemyOperatorCorporationLookup:
    """同一接続上で所属法人の存続状態を照会する実装。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def get_status(self, corporation_id: str) -> str | None:
        """法人が存在すれば存続状態文字列、存在しなければ None を返す。"""
        stmt = select(corporations_table.c.status).where(corporations_table.c.id == corporation_id)
        row = self._connection.execute(stmt).first()
        return str(row[0]) if row is not None else None
