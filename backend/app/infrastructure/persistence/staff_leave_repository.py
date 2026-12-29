"""スタッフの休業・復職記録の追記専用永続化。"""

from datetime import UTC, date, datetime

from sqlalchemy import Connection, RowMapping, func, insert, select

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.entities import StaffLeaveRecord
from app.domain.staff.identifiers import StaffId, StaffLeaveId
from app.domain.staff.value_objects import LeaveCategory
from app.domain.store.identifiers import StoreId
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.database import (
    staff_leave_revisions_table as revisions,
)


def _time(stamp: AwareDatetime) -> str:
    """記録日時をUTCのISO文字列へ変換する。"""
    return stamp.value.astimezone(UTC).isoformat(timespec="microseconds")


def _restore(row: RowMapping) -> AuditedAggregate[StaffLeaveRecord]:
    """行から休業記録と監査情報を復元する。"""
    recorded_at = AwareDatetime(datetime.fromisoformat(row["recorded_at"]))
    item = StaffLeaveRecord(
        id=StaffLeaveId(row["record_id"]),
        staff_id=StaffId(row["staff_id"]),
        category=LeaveCategory(row["category"]),
        store_id=StoreId(row["store_id"]),
        start_date=date.fromisoformat(row["start_date"]),
        end_date=date.fromisoformat(row["end_date"]) if row["end_date"] else None,
        return_date=date.fromisoformat(row["return_date"]) if row["return_date"] else None,
        return_store_id=StoreId(row["return_store_id"]) if row["return_store_id"] else None,
        recorded_at=recorded_at,
    )
    return AuditedAggregate(
        item,
        {recorded_at.value.astimezone(UTC): AuditMetadata(recorded_by=row["recorded_by"])},
    )


class SqlAlchemyStaffLeaveRepository:
    """記録時点における各休業記録の最新改訂を取得する。"""

    def __init__(self, connection: Connection, audit_context: AuditContext) -> None:
        self._connection = connection
        self._audit_context = audit_context

    def latest(
        self, staff_id: StaffId, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedAggregate[StaffLeaveRecord], ...]:
        """指定スタッフの休業記録の最新改訂を返す。"""
        query = select(
            *revisions.c,
            func.row_number()
            .over(partition_by=revisions.c.record_id, order_by=revisions.c.recorded_at.desc())
            .label("revision_rank"),
        ).where(revisions.c.staff_id == staff_id.value)
        if recorded_as_of is not None:
            query = query.where(revisions.c.recorded_at <= _time(recorded_as_of))
        ranked = query.subquery()
        stmt = (
            select(ranked)
            .where(ranked.c.revision_rank == 1)
            .order_by(ranked.c.start_date.desc(), ranked.c.record_id)
        )
        return tuple(map(_restore, self._connection.execute(stmt).mappings()))

    def append(self, item: StaffLeaveRecord) -> None:
        """休業記録の改訂を追記する。"""
        if item.recorded_at is None:
            raise ValueError("休業記録の記録日時が必要です。")
        self._connection.execute(
            insert(revisions).values(
                record_id=item.id.value,
                staff_id=item.staff_id.value,
                category=item.category.value,
                store_id=item.store_id.value,
                start_date=item.start_date.isoformat(),
                end_date=item.end_date.isoformat() if item.end_date else None,
                return_date=item.return_date.isoformat() if item.return_date else None,
                return_store_id=item.return_store_id.value if item.return_store_id else None,
                recorded_at=_time(item.recorded_at),
                recorded_by=self._audit_context.current.recorded_by,
            )
        )
