"""SQLAlchemy を用いた CorporationQueryPort 実装。"""

from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta, timezone

import sqlalchemy as sa
from sqlalchemy import Engine, RowMapping, func, or_, select, text

from app.application.corporate.contracts import (
    CorporationItem,
    CorporationListResult,
    ListCorporationsQuery,
)
from app.application.foundation.audit import AuditedAggregate
from app.domain.corporate.entities import Corporation
from app.domain.corporate.identifiers import CorporationId
from app.infrastructure.persistence.corporation_repository import (
    SqlAlchemyCorporationRepository,
    _build_corporation,
)
from app.infrastructure.persistence.database import corporation_history_table, corporations_table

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
) -> CorporationItem:
    raw_number = row["corporate_number"]
    return CorporationItem(
        id=str(row["id"]),
        category=str(row["category"]),
        name=str(row["name"]),
        corporate_number=str(raw_number) if raw_number is not None else None,
        address=str(row["address"]),
        status=str(row["status"]),
        created_at=_parse_iso_utc(str(row["created_at"])),
        updated_at=_parse_iso_utc(str(row["updated_at"])),
        valid_from=valid_from,
        valid_to=valid_to,
        usage_status=str(row["usage_status"]),
        representative_name=str(row["representative_name"]),
    )


def _current_periods_by_corporation_id(
    connection: sa.Connection,
    corp_rows: Sequence[RowMapping],
    today: date,
) -> dict[str, tuple[date, date | None]]:
    if not corp_rows:
        return {}
    corp_by_id = {str(row["id"]): row for row in corp_rows}
    stmt = (
        select(corporation_history_table)
        .where(corporation_history_table.c.corporation_id.in_(list(corp_by_id)))
        .order_by(corporation_history_table.c.corporation_id, corporation_history_table.c.sequence)
    )
    grouped: dict[str, list[RowMapping]] = {}
    for row in connection.execute(stmt).mappings():
        grouped.setdefault(str(row["corporation_id"]), []).append(row)

    periods: dict[str, tuple[date, date | None]] = {}
    for corp_id, history_rows in grouped.items():
        corporation = _build_corporation(corp_by_id[corp_id], history_rows)
        period = corporation.current_snapshot(today).period
        periods[corp_id] = (period.valid_from, period.valid_to)
    return periods


class SqlAlchemyCorporationQueryPort:
    """法人の読み取り投影と検索を担うクエリポート実装。"""

    def __init__(self, engine: Engine) -> None:
        # 法人の現在行と履歴を別々に取得する間に更新が確定しても、同じ版を参照する。
        self._engine = (
            engine.execution_options(isolation_level="REPEATABLE READ")
            if engine.dialect.name == "postgresql"
            else engine
        )

    def get_corporation(self, corporation_id: str) -> CorporationItem | None:
        """ID に一致する法人投影を返す。"""
        stmt = select(corporations_table).where(corporations_table.c.id == corporation_id)
        today = datetime.now(_JAPAN_TIME).date()
        with self._engine.connect() as connection:
            row = connection.execute(stmt).mappings().first()
            if row is None:
                return None
            periods = _current_periods_by_corporation_id(connection, [row], today)
        valid_from, valid_to = periods.get(corporation_id, (None, None))
        return _row_to_item(row, valid_from=valid_from, valid_to=valid_to)

    def list_corporations(self, query: ListCorporationsQuery) -> CorporationListResult:
        """検索条件に一致する法人投影一覧を作成日時降順で返す。"""
        is_sqlite = self._engine.dialect.name == "sqlite"
        stmt = select(corporations_table)
        if query.category is not None:
            stmt = stmt.where(corporations_table.c.category == query.category)
        if query.status is not None:
            stmt = stmt.where(corporations_table.c.status == query.status)
        if query.usage_status is not None:
            stmt = stmt.where(corporations_table.c.usage_status == query.usage_status)
        if query.query is not None:
            if is_sqlite:
                stmt = stmt.where(
                    or_(
                        func.unicode_contains(corporations_table.c.name, query.query),
                        func.unicode_contains(
                            corporations_table.c.representative_name, query.query
                        ),
                        func.unicode_contains(corporations_table.c.address, query.query),
                        func.unicode_contains(corporations_table.c.corporate_number, query.query),
                    )
                )
            else:
                escaped = query.query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                pattern = f"%{escaped}%"
                stmt = stmt.where(
                    or_(
                        corporations_table.c.name.ilike(pattern, escape="\\"),
                        corporations_table.c.representative_name.ilike(pattern, escape="\\"),
                        corporations_table.c.address.ilike(pattern, escape="\\"),
                        corporations_table.c.corporate_number.ilike(pattern, escape="\\"),
                    )
                )
        if is_sqlite:
            stmt = stmt.order_by(corporations_table.c.created_at.desc(), text("rowid DESC"))
        else:
            stmt = stmt.order_by(
                corporations_table.c.created_at.desc(),
                corporations_table.c.id.desc(),
            )

        today = datetime.now(_JAPAN_TIME).date()
        with self._engine.connect() as connection:
            rows = connection.execute(stmt).mappings().all()
            periods = _current_periods_by_corporation_id(connection, rows, today)

        items = tuple(
            _row_to_item(
                row,
                valid_from=periods.get(str(row["id"]), (None, None))[0],
                valid_to=periods.get(str(row["id"]), (None, None))[1],
            )
            for row in rows
        )
        return CorporationListResult(items=items, total=len(items))

    def get_corporation_aggregate(
        self, corporation_id: CorporationId
    ) -> AuditedAggregate[Corporation] | None:
        """法人の存在と履歴を集約と監査メタデータとして同じ読み取りトランザクションで取得する。"""
        with self._engine.connect() as connection:
            return SqlAlchemyCorporationRepository(connection).get_with_audit(corporation_id)
