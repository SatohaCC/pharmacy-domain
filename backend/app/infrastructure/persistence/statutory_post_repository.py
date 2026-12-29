"""SQLAlchemy を用いた StatutoryPostRepository 実装。"""

from datetime import date

from sqlalchemy import Connection, RowMapping, insert, select, update

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.staff.entities import StatutoryPostAssignment
from app.domain.staff.identifiers import StaffId
from app.domain.staff.value_objects import (
    StatutoryPostScope,
    StatutoryPostType,
)
from app.domain.store.identifiers import StoreId
from app.infrastructure.persistence.database import tenant_statutory_posts_table


def _row_to_assignment(row: RowMapping) -> StatutoryPostAssignment:
    store_raw = row["store_id"]
    valid_to_raw = row["valid_to"]
    ended_by_raw = row["ended_by"]
    ended_at_raw = row["ended_at"]
    return StatutoryPostAssignment(
        id=str(row["id"]),
        tenant_id=TenantId(str(row["tenant_id"])),
        post_type=StatutoryPostType(str(row["post_type"])),
        scope_type=StatutoryPostScope(str(row["scope_type"])),
        store_id=StoreId(str(store_raw)) if store_raw is not None else None,
        staff_id=StaffId(str(row["staff_id"])),
        user_id=UserId(str(row["user_id"])),
        valid_from=(
            row["valid_from"]
            if isinstance(row["valid_from"], date)
            else date.fromisoformat(str(row["valid_from"]))
        ),
        valid_to=(
            None
            if valid_to_raw is None
            else (
                valid_to_raw
                if isinstance(valid_to_raw, date)
                else date.fromisoformat(str(valid_to_raw))
            )
        ),
        appointed_by=UserId(str(row["appointed_by"])),
        appointed_at=AwareDatetime.parse(str(row["appointed_at"])),
        ended_by=UserId(str(ended_by_raw)) if ended_by_raw is not None else None,
        ended_at=AwareDatetime.parse(str(ended_at_raw)) if ended_at_raw is not None else None,
    )


class SqlAlchemyStatutoryPostRepository:
    """SQLAlchemy Core による汎用法定ポスト就任リポジトリ。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def list_for_tenant(
        self,
        tenant_id: TenantId,
        *,
        post_type: StatutoryPostType | None = None,
        include_history: bool = False,
    ) -> tuple[StatutoryPostAssignment, ...]:
        """法人の法定ポスト就任一覧を返す。"""
        conditions = [tenant_statutory_posts_table.c.tenant_id == tenant_id.value]
        if post_type is not None:
            conditions.append(tenant_statutory_posts_table.c.post_type == post_type.value)
        if not include_history:
            conditions.append(tenant_statutory_posts_table.c.ended_at.is_(None))
        stmt = (
            select(tenant_statutory_posts_table)
            .where(*conditions)
            .order_by(tenant_statutory_posts_table.c.appointed_at.desc())
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(_row_to_assignment(row) for row in rows)

    def get_active(
        self,
        tenant_id: TenantId,
        post_type: StatutoryPostType,
        *,
        scope_type: StatutoryPostScope,
        store_id: StoreId | None = None,
    ) -> StatutoryPostAssignment | None:
        """指定範囲で現在有効な法定ポスト就任を返す。"""
        conditions = [
            tenant_statutory_posts_table.c.tenant_id == tenant_id.value,
            tenant_statutory_posts_table.c.post_type == post_type.value,
            tenant_statutory_posts_table.c.scope_type == scope_type.value,
            tenant_statutory_posts_table.c.ended_at.is_(None),
        ]
        if store_id is None:
            conditions.append(tenant_statutory_posts_table.c.store_id.is_(None))
        else:
            conditions.append(tenant_statutory_posts_table.c.store_id == store_id.value)
        stmt = select(tenant_statutory_posts_table).where(*conditions)
        row = self._connection.execute(stmt).mappings().first()
        return _row_to_assignment(row) if row is not None else None

    def list_active_for_staff(
        self, tenant_id: TenantId, staff_id: StaffId
    ) -> tuple[StatutoryPostAssignment, ...]:
        """指定スタッフが現在就任中の有効な法定ポスト一覧を返す。"""
        stmt = select(tenant_statutory_posts_table).where(
            tenant_statutory_posts_table.c.tenant_id == tenant_id.value,
            tenant_statutory_posts_table.c.staff_id == staff_id.value,
            tenant_statutory_posts_table.c.ended_at.is_(None),
        )
        rows = self._connection.execute(stmt).mappings().all()
        return tuple(_row_to_assignment(row) for row in rows)

    def add(self, assignment: StatutoryPostAssignment) -> None:
        """新しい法定ポスト就任を INSERT する。"""
        stmt = insert(tenant_statutory_posts_table).values(
            id=assignment.id,
            tenant_id=assignment.tenant_id.value,
            post_type=assignment.post_type.value,
            scope_type=assignment.scope_type.value,
            store_id=assignment.store_id.value if assignment.store_id is not None else None,
            staff_id=assignment.staff_id.value,
            user_id=assignment.user_id.value,
            valid_from=assignment.valid_from,
            valid_to=assignment.valid_to,
            appointed_by=assignment.appointed_by.value,
            appointed_at=assignment.appointed_at.value.isoformat(),
            ended_by=assignment.ended_by.value if assignment.ended_by is not None else None,
            ended_at=assignment.ended_at.value.isoformat()
            if assignment.ended_at is not None
            else None,
        )
        self._connection.execute(stmt)

    def save(self, assignment: StatutoryPostAssignment) -> None:
        """法定ポスト就任の終了状態を反映する。"""
        stmt = (
            update(tenant_statutory_posts_table)
            .where(tenant_statutory_posts_table.c.id == assignment.id)
            .values(
                valid_to=assignment.valid_to,
                ended_by=assignment.ended_by.value if assignment.ended_by is not None else None,
                ended_at=(
                    assignment.ended_at.value.isoformat()
                    if assignment.ended_at is not None
                    else None
                ),
            )
        )
        self._connection.execute(stmt)
