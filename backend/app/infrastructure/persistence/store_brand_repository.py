"""SQLAlchemy を用いた StoreBrandAssignmentRepository 実装。"""

from sqlalchemy import Connection, RowMapping, insert, select, update
from sqlalchemy.exc import IntegrityError

from app.application.foundation.audit import AuditMetadata
from app.domain.foundation.exceptions import DomainConflictError
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import StoreBrandAssignment
from app.domain.store.identifiers import StoreBrandAssignmentId, StoreId
from app.domain.store.primitives import StoreBrandName
from app.domain.store.value_objects import StoreBrandAssignmentRevision
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.database import (
    store_brand_assignment_revisions_table,
    store_brand_assignments_table,
    store_brand_catalog_links_table,
)
from app.infrastructure.persistence.store_location_repository import parse_iso_utc, stored_time


def row_to_store_brand(row: RowMapping, *, id_column: str = "id") -> StoreBrandAssignment:
    """DB 行から StoreBrandAssignment を復元する。"""
    return StoreBrandAssignment(
        id=StoreBrandAssignmentId(str(row[id_column])),
        store_id=StoreId(str(row["store_id"])),
        brand_name=StoreBrandName(str(row["brand_name"])),
        period=EffectiveDateRange(row["valid_from"], row["valid_to"]),
        recorded_at=parse_iso_utc(str(row["recorded_at"])),
        catalog_brand_id=row.get("catalog_brand_id"),
    )


def row_to_brand_revision(
    row: RowMapping,
) -> tuple[StoreBrandAssignmentRevision, AuditMetadata]:
    """改訂行から StoreBrandAssignmentRevision と AuditMetadata を復元する。"""
    raw_evidence = row["evidence"]
    raw_recorded_by = row["recorded_by"]
    revision = StoreBrandAssignmentRevision(
        brand_name=StoreBrandName(str(row["brand_name"])),
        period=EffectiveDateRange(row["valid_from"], row["valid_to"]),
        recorded_at=parse_iso_utc(str(row["recorded_at"])),
        catalog_brand_id=row.get("catalog_brand_id"),
    )
    audit = AuditMetadata(
        evidence=str(raw_evidence) if raw_evidence is not None else None,
        recorded_by=str(raw_recorded_by) if raw_recorded_by is not None else None,
    )
    return revision, audit


class SqlAlchemyStoreBrandAssignmentRepository:
    """単一トランザクション上で屋号割当の現在投影と改訂履歴を保存する。"""

    def __init__(
        self,
        connection: Connection,
        audit_context: AuditContext | None = None,
    ) -> None:
        self._connection = connection
        self._audit_context = audit_context or AuditContext()

    def _insert_revision(self, assignment: StoreBrandAssignment) -> None:
        audit = self._audit_context.current
        self._connection.execute(
            insert(store_brand_assignment_revisions_table).values(
                assignment_id=assignment.id.value,
                recorded_at=stored_time(assignment.recorded_at),
                brand_name=assignment.brand_name.value,
                valid_from=assignment.period.valid_from,
                valid_to=assignment.period.valid_to,
                evidence=audit.evidence,
                recorded_by=audit.recorded_by,
            )
        )

    def add(self, assignment: StoreBrandAssignment) -> None:
        """屋号割当の現在投影と初回改訂を保存する。"""
        try:
            self._connection.execute(
                insert(store_brand_assignments_table).values(
                    id=assignment.id.value,
                    store_id=assignment.store_id.value,
                    brand_name=assignment.brand_name.value,
                    valid_from=assignment.period.valid_from,
                    valid_to=assignment.period.valid_to,
                    recorded_at=stored_time(assignment.recorded_at),
                )
            )
            self._insert_revision(assignment)
        except IntegrityError as exc:
            raise DomainConflictError(
                "屋号割当の登録が競合しました。",
                code="STORE_BRAND_CONFLICT",
            ) from exc

    def get(
        self, store_id: StoreId, assignment_id: StoreBrandAssignmentId
    ) -> StoreBrandAssignment | None:
        """現在投影から屋号割当を取得する。"""
        assignments = store_brand_assignments_table
        links = store_brand_catalog_links_table
        stmt = (
            select(assignments, links.c.catalog_brand_id)
            .outerjoin(links, links.c.assignment_id == assignments.c.id)
            .where(
                assignments.c.id == assignment_id.value, assignments.c.store_id == store_id.value
            )
        )
        row = self._connection.execute(stmt).mappings().first()
        return row_to_store_brand(row) if row is not None else None

    def list_by_store(self, store_id: StoreId) -> tuple[StoreBrandAssignment, ...]:
        """店舗に紐づく全屋号割当の現在投影を取得する。"""
        stmt = (
            select(store_brand_assignments_table)
            .where(store_brand_assignments_table.c.store_id == store_id.value)
            .order_by(
                store_brand_assignments_table.c.valid_from.asc(),
                store_brand_assignments_table.c.recorded_at.asc(),
                store_brand_assignments_table.c.id.asc(),
            )
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(row_to_store_brand(row) for row in rows)

    def save(self, assignment: StoreBrandAssignment) -> None:
        """現在投影を更新し、改訂履歴を 1 行追記する。"""
        try:
            self._connection.execute(
                update(store_brand_assignments_table)
                .where(
                    store_brand_assignments_table.c.id == assignment.id.value,
                    store_brand_assignments_table.c.store_id == assignment.store_id.value,
                )
                .values(
                    brand_name=assignment.brand_name.value,
                    valid_from=assignment.period.valid_from,
                    valid_to=assignment.period.valid_to,
                    recorded_at=stored_time(assignment.recorded_at),
                )
            )
            self._insert_revision(assignment)
        except IntegrityError as exc:
            raise DomainConflictError(
                "屋号割当の更新が競合しました。",
                code="STORE_BRAND_CONFLICT",
            ) from exc
