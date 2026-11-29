"""SQLAlchemy を用いた StoreRepository / OperatorCorporationLookup 実装。"""

from datetime import UTC, date, datetime

from sqlalchemy import Connection, RowMapping, func, insert, select, update

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainConflictError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import PharmacyStore
from app.domain.store.exceptions import StoreNotFoundError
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
    StoreSystemInputStatus,
    StoreSystemInputStatusChanged,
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
    """単一トランザクション接続上で店舗集約をイベント履歴ごと永続化するリポジトリ。"""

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

    def add(self, store: PharmacyStore, *, as_of_today: date) -> None:
        """新規店舗の現在投影と全イベントを保存する。"""
        snap = store.current_snapshot(as_of_today)
        self._connection.execute(
            insert(stores_table).values(
                id=store.id.value,
                corporation_id=snap.corporation_id.value,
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
        audited = self.get_with_audit(store_id)
        return audited.aggregate if audited is not None else None

    def get_with_audit(self, store_id: StoreId) -> AuditedAggregate[PharmacyStore] | None:
        """ID に一致する店舗集約と監査メタデータをイベント履歴から復元する。"""
        stmt = (
            select(store_events_table)
            .where(store_events_table.c.store_id == store_id.value)
            .order_by(store_events_table.c.sequence)
        )
        rows = list(self._connection.execute(stmt).mappings())
        if not rows:
            return None
        events = tuple(row_to_store_event(row) for row in rows)
        audit_by_recorded_at = dict(_row_to_audit(row) for row in rows)
        return AuditedAggregate(
            aggregate=PharmacyStore(id=store_id, events=events),
            audit_by_recorded_at=audit_by_recorded_at,
        )

    def save(self, store: PharmacyStore, *, as_of_today: date) -> None:
        """現在投影を更新し、未保存の追記イベントを保存する。"""
        snap = store.current_snapshot(as_of_today)
        stmt = (
            update(stores_table)
            .where(stores_table.c.id == store.id.value)
            .values(
                corporation_id=snap.corporation_id.value,
                name=snap.name.value,
                business_status=snap.business_status.value,
                system_input_status=snap.system_input_status.value,
                updated_at=_stored_time(store.updated_at),
            )
        )
        result = self._connection.execute(stmt)
        if result.rowcount == 0:
            raise StoreNotFoundError(store.id.value)
        existing_count = self._connection.execute(
            select(func.count())
            .select_from(store_events_table)
            .where(store_events_table.c.store_id == store.id.value)
        ).scalar_one()
        if existing_count > len(store.events):
            raise DomainConflictError(
                "店舗履歴の整合性が一致しません。",
                code="STORE_CONFLICT",
                details={"store_id": store.id.value},
            )
        for event in store.events[existing_count:]:
            self._insert_event(store.id, event)


class SqlAlchemyOperatorCorporationLookup:
    """同一接続上で所属法人の存続状態を照会する実装。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def get_status(self, corporation_id: str) -> str | None:
        """法人が存在すれば存続状態文字列、存在しなければ None を返す。"""
        stmt = select(corporations_table.c.status).where(corporations_table.c.id == corporation_id)
        row = self._connection.execute(stmt).first()
        return str(row[0]) if row is not None else None
