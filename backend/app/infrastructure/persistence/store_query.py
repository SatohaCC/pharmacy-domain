"""SQLAlchemy を用いた StoreQueryGateway 実装。"""

from datetime import UTC, date, datetime, timedelta, timezone

import sqlalchemy as sa
from sqlalchemy import Engine, RowMapping, func, select, text

from app.application.store.contracts import ListStoresQuery, StoreItem, StoreListResult
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import StoreOperatorAssignment
from app.domain.store.history import StoreHistory, StoreHistoryRecord
from app.domain.store.identifiers import StoreId
from app.infrastructure.persistence.database import (
    store_history_table,
    store_operator_assignment_revisions_table,
    store_operator_assignments_table,
    stores_table,
)
from app.infrastructure.persistence.store_repository import (
    SqlAlchemyStoreOperatorAssignmentRepository,
    SqlAlchemyStoreRepository,
    group_rows_to_operator_assignments,
    row_to_store_history_record,
)

_JAPAN_TIME = timezone(timedelta(hours=9))


def _parse_iso_utc(raw: str) -> datetime:
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def _row_to_item(
    row: RowMapping,
    *,
    current_operator_corporation_id: str | None = None,
    valid_from: date | None = None,
    valid_to: date | None = None,
) -> StoreItem:
    return StoreItem(
        id=str(row["id"]),
        name=str(row["name"]),
        business_status=str(row["business_status"]),
        system_input_status=str(row["system_input_status"]),
        created_at=_parse_iso_utc(str(row["created_at"])),
        updated_at=_parse_iso_utc(str(row["updated_at"])),
        current_operator_corporation_id=current_operator_corporation_id,
        valid_from=valid_from,
        valid_to=valid_to,
    )


def _current_periods_by_store_id(
    connection: sa.Connection,
    store_ids: list[str],
    today: date,
) -> dict[str, tuple[date, date | None]]:
    if not store_ids:
        return {}
    stmt = (
        select(store_history_table, stores_table.c.created_at)
        .join(stores_table, store_history_table.c.store_id == stores_table.c.id)
        .where(store_history_table.c.store_id.in_(store_ids))
        .order_by(store_history_table.c.store_id, store_history_table.c.sequence)
    )
    grouped: dict[str, list[StoreHistoryRecord]] = {}
    for row in connection.execute(stmt).mappings():
        sid = str(row["store_id"])
        grouped.setdefault(sid, []).append(row_to_store_history_record(row))

    periods: dict[str, tuple[date, date | None]] = {}
    for sid, records in grouped.items():
        current = StoreHistory(tuple(records)).at(today) or records[-1]
        periods[sid] = (current.period.valid_from, current.period.valid_to)
    return periods


def _current_operators_by_store_id(
    connection: sa.Connection,
    store_ids: list[str],
    today: date,
) -> dict[str, str]:
    if not store_ids:
        return {}
    a = store_operator_assignments_table
    r = store_operator_assignment_revisions_table
    stmt = (
        select(a, r.c.recorded_at, r.c.valid_from, r.c.valid_to, r.c.evidence, r.c.recorded_by)
        .join(r, r.c.assignment_id == a.c.id)
        .where(a.c.store_id.in_(store_ids))
        .order_by(a.c.store_id, a.c.id, r.c.recorded_at)
    )
    grouped_rows: dict[str, list[RowMapping]] = {}
    for row in connection.execute(stmt).mappings():
        grouped_rows.setdefault(str(row["store_id"]), []).append(row)

    operators: dict[str, str] = {}
    for sid, rows in grouped_rows.items():
        assignments = group_rows_to_operator_assignments(rows)
        active = [item for item in assignments if item.period.contains(today)]
        chosen = active[-1] if active else assignments[-1]
        operators[sid] = chosen.operator_corporation_id.value
    return operators


class SqlAlchemyStoreQueryGateway:
    """店舗の読み取り投影と検索を担うクエリゲートウェイ実装。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get_store(self, store_id: str) -> StoreItem | None:
        """ID に一致する店舗投影を返す。"""
        stmt = select(stores_table).where(stores_table.c.id == store_id)
        today = datetime.now(_JAPAN_TIME).date()
        with self._engine.connect() as connection:
            row = connection.execute(stmt).mappings().first()
            if row is None:
                return None
            periods = _current_periods_by_store_id(connection, [store_id], today)
            operators = _current_operators_by_store_id(connection, [store_id], today)
        valid_from, valid_to = periods.get(store_id, (None, None))
        return _row_to_item(
            row,
            current_operator_corporation_id=operators.get(store_id),
            valid_from=valid_from,
            valid_to=valid_to,
        )

    def list_stores(self, query: ListStoresQuery) -> StoreListResult:
        """検索条件に一致する店舗投影一覧を作成日時降順で返す。"""
        is_sqlite = self._engine.dialect.name == "sqlite"
        stmt = select(stores_table)
        if query.business_status is not None:
            stmt = stmt.where(stores_table.c.business_status == query.business_status)
        if query.query is not None:
            if is_sqlite:
                stmt = stmt.where(func.unicode_contains(stores_table.c.name, query.query))
            else:
                escaped = query.query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                stmt = stmt.where(stores_table.c.name.ilike(f"%{escaped}%", escape="\\"))

        if is_sqlite:
            stmt = stmt.order_by(stores_table.c.created_at.desc(), text("rowid DESC"))
        else:
            stmt = stmt.order_by(stores_table.c.created_at.desc(), stores_table.c.id.desc())

        today = datetime.now(_JAPAN_TIME).date()
        with self._engine.connect() as connection:
            rows = connection.execute(stmt).mappings().all()
            store_ids = [str(row["id"]) for row in rows]
            periods = _current_periods_by_store_id(connection, store_ids, today)
            operators = _current_operators_by_store_id(connection, store_ids, today)

        items_list: list[StoreItem] = []
        for row in rows:
            sid = str(row["id"])
            op_id = operators.get(sid)
            if query.operator_corporation_id is not None and op_id != query.operator_corporation_id:
                continue
            valid_from, valid_to = periods.get(sid, (None, None))
            items_list.append(
                _row_to_item(
                    row,
                    current_operator_corporation_id=op_id,
                    valid_from=valid_from,
                    valid_to=valid_to,
                )
            )
        items = tuple(items_list)
        return StoreListResult(items=items, total=len(items))

    def get_history(self, store_id: StoreId) -> tuple[StoreHistoryRecord, ...] | None:
        """店舗が存在すれば変更履歴、存在しなければ None を返す。"""
        with self._engine.connect() as connection:
            history = SqlAlchemyStoreRepository(connection).get_history(store_id)
            if history is None:
                return None
            return history.records

    def list_operator_assignments(
        self,
        store_id: StoreId,
        as_of: date | None = None,
        recorded_as_of: AwareDatetime | None = None,
    ) -> tuple[StoreOperatorAssignment, ...] | None:
        """店舗が存在すれば開設者関係一覧（as_of / recorded_as_of 指定可）、存在しなければ None。"""
        with self._engine.connect() as connection:
            if SqlAlchemyStoreRepository(connection).get(store_id) is None:
                return None
            assignments = SqlAlchemyStoreOperatorAssignmentRepository(connection).list_by_store(
                store_id
            )
            filtered: list[StoreOperatorAssignment] = []
            for item in assignments:
                rev = item.revision_at(recorded_as_of)
                if rev is None:
                    continue
                if as_of is not None and not rev.period.contains(as_of):
                    continue
                filtered.append(item)
            return tuple(filtered)
