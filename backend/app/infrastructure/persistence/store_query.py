"""SQLAlchemy を用いた StoreQueryGateway 実装。"""

from datetime import UTC, date, datetime, timedelta, timezone

import sqlalchemy as sa
from sqlalchemy import Engine, RowMapping, case, func, select, text

from app.application.foundation.audit import AuditedAggregate
from app.application.store.contracts import ListStoresQuery, StoreItem, StoreListResult
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import StoreHistory
from app.infrastructure.persistence.database import (
    store_events_table,
    stores_table,
)
from app.infrastructure.persistence.store_brand_query import (
    load_effective_brand_names_by_store_id,
)
from app.infrastructure.persistence.store_repository import load_store_history

_JAPAN_TIME = timezone(timedelta(hours=9))


def _parse_iso_utc(raw: str) -> datetime:
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def _row_to_item(
    row: RowMapping,
    *,
    valid_from: date | None = None,
    valid_to: date | None = None,
    brand_name: str | None = None,
) -> StoreItem:
    return StoreItem(
        id=str(row["id"]),
        corporation_id=str(row["corporation_id"]),
        name=str(row["name"]),
        business_status=str(row["business_status"]),
        system_input_status=str(row["system_input_status"]),
        created_at=_parse_iso_utc(str(row["created_at"])),
        updated_at=_parse_iso_utc(str(row["updated_at"])),
        valid_from=valid_from,
        valid_to=valid_to,
        brand_name=brand_name,
    )


def _current_periods_by_store_id(
    connection: sa.Connection,
    store_ids: list[str],
    today: date,
) -> dict[str, tuple[date, date | None]]:
    if not store_ids:
        return {}
    events = store_events_table.c
    starts = (
        select(
            events.store_id,
            func.coalesce(
                func.max(case((events.effective_date <= today, events.effective_date))),
                func.min(events.effective_date),
            ).label("valid_from"),
        )
        .where(events.store_id.in_(store_ids))
        .group_by(events.store_id)
        .subquery()
    )
    end = (
        select(func.min(events.effective_date))
        .where(events.store_id == starts.c.store_id, events.effective_date > starts.c.valid_from)
        .scalar_subquery()
    )
    rows = connection.execute(select(starts.c.store_id, starts.c.valid_from, end))
    return {store_id: (valid_from, valid_to) for store_id, valid_from, valid_to in rows}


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
            brands = load_effective_brand_names_by_store_id(connection, [store_id], as_of=today)
        valid_from, valid_to = periods.get(store_id, (None, None))
        return _row_to_item(
            row,
            valid_from=valid_from,
            valid_to=valid_to,
            brand_name=brands.get(store_id),
        )

    def list_stores(self, query: ListStoresQuery) -> StoreListResult:
        """検索条件に一致する店舗投影一覧を作成日時降順で返す。"""
        is_sqlite = self._engine.dialect.name == "sqlite"
        stmt = select(stores_table)
        if query.corporation_id is not None:
            stmt = stmt.where(stores_table.c.corporation_id == query.corporation_id)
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
            brands = load_effective_brand_names_by_store_id(connection, store_ids, as_of=today)

        items = tuple(
            _row_to_item(
                row,
                valid_from=periods.get(str(row["id"]), (None, None))[0],
                valid_to=periods.get(str(row["id"]), (None, None))[1],
                brand_name=brands.get(str(row["id"])),
            )
            for row in rows
        )
        return StoreListResult(items=items, total=len(items))

    def get_store_history(self, store_id: StoreId) -> AuditedAggregate[StoreHistory] | None:
        """店舗の履歴と監査メタデータを返す。"""
        with self._engine.connect() as connection:
            return load_store_history(connection, store_id)
