"""管理薬剤師就任の追記専用永続化。"""

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import ColumnElement, Connection, RowMapping, func, insert, select

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.entities import StaffAppointment
from app.domain.staff.identifiers import StaffId
from app.domain.staff.value_objects import DeclarationState
from app.domain.store.identifiers import StoreId
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.database import staff_appointment_revisions_table as revisions


def _time(stamp: AwareDatetime) -> str:
    return stamp.value.astimezone(UTC).isoformat(timespec="microseconds")


def _restore(row: RowMapping) -> AuditedAggregate[StaffAppointment]:
    item = StaffAppointment(
        row["appointment_id"],
        StaffId(row["staff_id"]),
        StoreId(row["store_id"]),
        EffectiveDateRange(row["valid_from"], row["valid_to"]),
        EffectiveDateRange(row["tenure_from"], row["tenure_to"]),
        Decimal(row["weekly_hours"]),
        DeclarationState(row["declaration"]),
        AwareDatetime(datetime.fromisoformat(row["recorded_at"])),
    )
    audit = AuditMetadata(recorded_by=row["recorded_by"])
    return AuditedAggregate(item, {item.recorded_at.value.astimezone(UTC): audit})


class SqlAlchemyStaffAppointmentsRepository:
    """記録時点における各就任の最新改訂を取得する。"""

    def __init__(self, connection: Connection, audit_context: AuditContext) -> None:
        self._connection = connection
        self._audit_context = audit_context

    def _latest_where(
        self,
        predicate: ColumnElement[bool],
        recorded_as_of: AwareDatetime | None,
    ) -> tuple[AuditedAggregate[StaffAppointment], ...]:
        query = select(
            *revisions.c,
            func.row_number()
            .over(partition_by=revisions.c.appointment_id, order_by=revisions.c.recorded_at.desc())
            .label("revision_rank"),
        ).where(predicate)
        if recorded_as_of is not None:
            query = query.where(revisions.c.recorded_at <= _time(recorded_as_of))
        ranked = query.subquery()
        stmt = (
            select(ranked)
            .where(ranked.c.revision_rank == 1)
            .order_by(ranked.c.valid_from, ranked.c.appointment_id)
        )
        return tuple(map(_restore, self._connection.execute(stmt).mappings()))

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedAggregate[StaffAppointment], ...]:
        return self._latest_where(revisions.c.staff_id == staff_id.value, recorded_as_of)

    def latest_for_store(
        self, store_id: StoreId, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedAggregate[StaffAppointment], ...]:
        """対象店舗に紐づく全スタッフの最新就任改訂を返す。"""
        return self._latest_where(revisions.c.store_id == store_id.value, recorded_as_of)

    def append(self, item: StaffAppointment) -> None:
        self._connection.execute(
            insert(revisions).values(
                appointment_id=item.id,
                staff_id=item.staff_id.value,
                store_id=item.store_id.value,
                valid_from=item.period.valid_from,
                valid_to=item.period.valid_to,
                tenure_from=item.tenure.valid_from,
                tenure_to=item.tenure.valid_to,
                weekly_hours=str(item.weekly_hours),
                declaration=item.declaration.value,
                recorded_at=_time(item.recorded_at),
                recorded_by=self._audit_context.current.recorded_by,
            )
        )
