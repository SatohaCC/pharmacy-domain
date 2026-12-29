"""スタッフの所属・配属改訂履歴の永続化。"""

from datetime import UTC, date, datetime

from sqlalchemy import Connection, RowMapping, func, insert, select, text
from sqlalchemy.exc import DBAPIError

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.errors import ApplicationConflictError
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.entities import StaffRelation
from app.domain.staff.identifiers import StaffId
from app.domain.staff.primitives import StaffRelationLabel
from app.domain.store.identifiers import StoreId
from app.infrastructure.persistence.database import (
    STORE_WRITE_LOCK_KEY,
    is_write_lock_conflict,
    staff_relation_revisions_table,
)
from app.infrastructure.persistence.store_repository import load_store_history

_table = staff_relation_revisions_table


def _time(stamp: AwareDatetime) -> str:
    return stamp.value.astimezone(UTC).isoformat(timespec="microseconds")


def _restore(row: RowMapping) -> tuple[StaffRelation, AuditMetadata]:
    revision = StaffRelation(
        row["relation_id"],
        StaffId(row["staff_id"]),
        StaffRelationLabel(row["category"]),
        EffectiveDateRange(
            date.fromisoformat(row["valid_from"]),
            date.fromisoformat(row["valid_to"]) if row["valid_to"] is not None else None,
        ),
        AwareDatetime(datetime.fromisoformat(row["recorded_at"])),
        StoreId(row["store_id"]) if row["store_id"] is not None else None,
        bool(row["cancelled"]),
    )
    return revision, AuditMetadata(recorded_by=row["recorded_by"])


class SqlAlchemyStaffRelationsRepository:
    """改訂を追記し、記録時点で最新の版を復元する。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[tuple[StaffRelation, AuditMetadata], ...]:
        stmt = select(
            *_table.c,
            func.row_number()
            .over(partition_by=_table.c.relation_id, order_by=_table.c.recorded_at.desc())
            .label("revision_rank"),
        ).where(_table.c.staff_id == staff_id.value)
        if recorded_as_of is not None:
            stmt = stmt.where(_table.c.recorded_at <= _time(recorded_as_of))
        revisions = stmt.subquery()
        query = (
            select(revisions)
            .where(revisions.c.revision_rank == 1)
            .order_by(revisions.c.valid_from, revisions.c.relation_id)
        )
        return tuple(map(_restore, self._connection.execute(query).mappings()))

    def all_revisions(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[tuple[StaffRelation, AuditMetadata], ...]:
        stmt = (
            select(_table)
            .where(_table.c.staff_id == staff_id.value)
            .order_by(_table.c.relation_id, _table.c.recorded_at)
        )
        if recorded_as_of is not None:
            stmt = stmt.where(_table.c.recorded_at <= _time(recorded_as_of))
        return tuple(map(_restore, self._connection.execute(stmt).mappings()))

    def store_name_at(
        self,
        store_id: StoreId,
        corporation_id: CorporationId,
        day: date,
        recorded_as_of: AwareDatetime | None,
    ) -> str | None:
        history = load_store_history(self._connection, store_id)
        if history is None:
            return None
        snapshot = history.aggregate.snapshot_at(day, recorded_as_of=recorded_as_of)
        if snapshot is None or snapshot.corporation_id != corporation_id:
            return None
        return snapshot.name.value

    def append(self, relation: StaffRelation, audit: AuditMetadata) -> None:
        self._connection.execute(
            insert(_table).values(
                relation_id=relation.id,
                staff_id=relation.staff_id.value,
                category=relation.category.value,
                valid_from=relation.period.valid_from.isoformat(),
                valid_to=relation.period.valid_to.isoformat() if relation.period.valid_to else None,
                recorded_at=_time(relation.recorded_at),
                recorded_by=audit.recorded_by,
                store_id=relation.store_id.value if relation.store_id else None,
                cancelled=relation.cancelled,
            )
        )

    def ownership_periods(
        self, store_id: StoreId, corporation_id: CorporationId, recorded_as_of: AwareDatetime | None
    ) -> tuple[tuple[EffectiveDateRange, AwareDatetime], ...]:
        if self._connection.dialect.name == "postgresql":
            try:
                self._connection.execute(
                    text("SELECT pg_advisory_xact_lock(:lock_key)"),
                    {"lock_key": STORE_WRITE_LOCK_KEY},
                )
            except DBAPIError as exc:
                if is_write_lock_conflict(exc):
                    raise ApplicationConflictError("店舗情報の変更が競合しました。") from exc
                raise
        history = load_store_history(self._connection, store_id)
        if history is None:
            return ()
        periods = history.aggregate.corporation_periods(recorded_as_of=recorded_as_of)
        return tuple(
            (
                ownership.period,
                ownership.recorded_at
                if ownership.period.valid_to is None
                else periods[index + 1].recorded_at,
            )
            for index, ownership in enumerate(periods)
            if ownership.corporation_id == corporation_id
        )
