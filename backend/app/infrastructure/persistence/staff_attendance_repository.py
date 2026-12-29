"""勤務予定と実績の時点照会・改訂追加。"""

from datetime import UTC, datetime

from sqlalchemy import Connection, RowMapping, func, insert, select

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.entities import WorkRecord
from app.domain.staff.identifiers import StaffId
from app.domain.staff.value_objects import WorkKind, WorkSpan
from app.domain.store.identifiers import StoreId
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.database import staff_table
from app.infrastructure.persistence.database import staff_work_revisions_table as work


def _time(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds")


def _span(start: str, end: str) -> WorkSpan:
    return WorkSpan(datetime.fromisoformat(start), datetime.fromisoformat(end))


def _restore(row: RowMapping) -> AuditedAggregate[WorkRecord]:
    item = WorkRecord(
        row["work_id"],
        StaffId(row["staff_id"]),
        StoreId(row["store_id"]),
        WorkKind(row["kind"]),
        _span(row["starts_at"], row["ends_at"]),
        tuple(_span(start, end) for start, end in row["breaks"]),
        row["confirmed"],
        AwareDatetime(datetime.fromisoformat(row["recorded_at"])),
    )
    audit = AuditMetadata(recorded_by=row["recorded_by"], evidence=row["correction_reason"])
    return AuditedAggregate(item, {item.recorded_at.value.astimezone(UTC): audit})


class SqlAlchemyStaffAttendanceRepository:
    """勤務記録の各改訂を保存する。"""

    def __init__(self, connection: Connection, audit_context: AuditContext) -> None:
        self._connection = connection
        self._audit_context = audit_context

    def latest(
        self,
        staff_id: StaffId,
        recorded_as_of: AwareDatetime | None,
    ) -> tuple[AuditedAggregate[WorkRecord], ...]:
        query = select(
            *work.c,
            func.row_number()
            .over(partition_by=work.c.work_id, order_by=work.c.recorded_at.desc())
            .label("revision_rank"),
        ).where(work.c.staff_id == staff_id.value)
        if recorded_as_of is not None:
            query = query.where(work.c.recorded_at <= _time(recorded_as_of.value))
        ranked = query.subquery()
        stmt = (
            select(ranked)
            .where(ranked.c.revision_rank == 1)
            .order_by(ranked.c.starts_at, ranked.c.work_id)
        )
        return tuple(map(_restore, self._connection.execute(stmt).mappings()))

    def history(self, staff_id: StaffId, work_id: str) -> tuple[AuditedAggregate[WorkRecord], ...]:
        stmt = (
            select(work)
            .where(work.c.staff_id == staff_id.value, work.c.work_id == work_id)
            .order_by(work.c.recorded_at)
        )
        return tuple(map(_restore, self._connection.execute(stmt).mappings()))

    def last_recorded_at(self, corporation_id: CorporationId) -> AwareDatetime | None:
        stmt = (
            select(func.max(work.c.recorded_at))
            .join(staff_table, staff_table.c.id == work.c.staff_id)
            .where(staff_table.c.corporation_id == corporation_id.value)
        )
        value = self._connection.execute(stmt).scalar_one()
        return AwareDatetime(datetime.fromisoformat(value)) if value is not None else None

    def confirmed_at_store(
        self,
        corporation_id: CorporationId,
        store_id: StoreId,
        period: WorkSpan,
        recorded_as_of: AwareDatetime,
    ) -> tuple[WorkRecord, ...]:
        ranked = (
            select(
                *work.c,
                func.row_number()
                .over(partition_by=work.c.work_id, order_by=work.c.recorded_at.desc())
                .label("revision_rank"),
            )
            .join(staff_table, staff_table.c.id == work.c.staff_id)
            .where(
                staff_table.c.corporation_id == corporation_id.value,
                work.c.recorded_at <= _time(recorded_as_of.value),
            )
            .subquery()
        )
        stmt = (
            select(ranked)
            .where(
                ranked.c.revision_rank == 1,
                ranked.c.store_id == store_id.value,
                ranked.c.kind == WorkKind.ACTUAL.value,
                ranked.c.confirmed.is_(True),
                ranked.c.starts_at < _time(period.end),
                ranked.c.ends_at > _time(period.start),
            )
            .order_by(ranked.c.starts_at, ranked.c.work_id)
        )
        return tuple(_restore(row).aggregate for row in self._connection.execute(stmt).mappings())

    def append(self, item: WorkRecord) -> None:
        audit = self._audit_context.current
        self._connection.execute(
            insert(work).values(
                work_id=item.id,
                staff_id=item.staff_id.value,
                store_id=item.store_id.value,
                kind=item.kind.value,
                starts_at=_time(item.span.start),
                ends_at=_time(item.span.end),
                breaks=[(_time(rest.start), _time(rest.end)) for rest in item.breaks],
                confirmed=item.confirmed,
                recorded_at=_time(item.recorded_at.value),
                recorded_by=audit.recorded_by,
                correction_reason=audit.evidence,
            )
        )
