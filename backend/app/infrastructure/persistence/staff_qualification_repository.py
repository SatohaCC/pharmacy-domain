"""スタッフ資格の追記専用永続化。"""

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import Connection, RowMapping, func, insert, select

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.entities import StaffQualification
from app.domain.staff.identifiers import StaffId
from app.domain.staff.primitives import (
    QualificationIdentifier,
    QualificationKind,
)
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.database import (
    staff_qualification_revisions_table as revisions,
)
from app.infrastructure.persistence.database import staff_table


def _time(stamp: AwareDatetime) -> str:
    return stamp.value.astimezone(UTC).isoformat(timespec="microseconds")


def _restore(row: RowMapping) -> AuditedAggregate[StaffQualification]:
    item = StaffQualification(
        row["qualification_id"],
        StaffId(row["staff_id"]),
        QualificationKind(row["kind"]),
        QualificationIdentifier(row["identifier"]),
        Decimal(row["experience_years"]),
        EffectiveDateRange(
            date.fromisoformat(row["valid_from"]),
            date.fromisoformat(row["valid_to"]) if row["valid_to"] else None,
        ),
        AwareDatetime(datetime.fromisoformat(row["recorded_at"])),
    )
    return AuditedAggregate(
        item,
        {item.recorded_at.value.astimezone(UTC): AuditMetadata(recorded_by=row["recorded_by"])},
    )


class SqlAlchemyStaffQualificationsRepository:
    """記録時点における各資格の最新改訂を取得する。"""

    def __init__(self, connection: Connection, audit_context: AuditContext) -> None:
        self._connection = connection
        self._audit_context = audit_context

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedAggregate[StaffQualification], ...]:
        query = select(
            *revisions.c,
            func.row_number()
            .over(
                partition_by=revisions.c.qualification_id, order_by=revisions.c.recorded_at.desc()
            )
            .label("revision_rank"),
        ).where(revisions.c.staff_id == staff_id.value)
        if recorded_as_of is not None:
            query = query.where(revisions.c.recorded_at <= _time(recorded_as_of))
        ranked = query.subquery()
        stmt = (
            select(ranked)
            .where(ranked.c.revision_rank == 1)
            .order_by(ranked.c.valid_from, ranked.c.qualification_id)
        )
        return tuple(map(_restore, self._connection.execute(stmt).mappings()))

    def last_recorded_at(self, corporation_id: CorporationId) -> AwareDatetime | None:
        """法人内の資格改訂の最新記録日時を返す。"""
        stmt = (
            select(func.max(revisions.c.recorded_at))
            .join(staff_table, staff_table.c.id == revisions.c.staff_id)
            .where(staff_table.c.corporation_id == corporation_id.value)
        )
        value = self._connection.execute(stmt).scalar_one()
        return AwareDatetime(datetime.fromisoformat(value)) if value is not None else None

    def append(self, item: StaffQualification) -> None:
        self._connection.execute(
            insert(revisions).values(
                qualification_id=item.id,
                staff_id=item.staff_id.value,
                kind=item.kind.value,
                identifier=item.identifier.value,
                experience_years=str(item.experience_years),
                valid_from=item.period.valid_from.isoformat(),
                valid_to=item.period.valid_to.isoformat() if item.period.valid_to else None,
                recorded_at=_time(item.recorded_at),
                recorded_by=self._audit_context.current.recorded_by,
            )
        )
