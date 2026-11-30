"""スタッフの SQLAlchemy 永続化。"""

from sqlalchemy import Connection, RowMapping, insert, select, update

from app.domain.auth.identifiers import UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.staff.entities import Staff
from app.domain.staff.identifiers import StaffId
from app.domain.staff.primitives import StaffContact, StaffNamePart
from app.infrastructure.persistence.database import (
    auth_users_table,
    corporations_table,
    staff_table,
)


def _restore(row: RowMapping) -> Staff:
    return Staff(
        StaffId(row["id"]),
        CorporationId(row["corporation_id"]),
        UserId(row["user_id"]),
        StaffNamePart(row["family_name"]),
        StaffNamePart(row["given_name"]),
        StaffContact(row["contact"]) if row["contact"] is not None else None,
        row["active"],
    )


def _profile(staff: Staff) -> dict[str, str | bool | None]:
    return {
        "family_name": staff.family_name.value,
        "given_name": staff.given_name.value,
        "contact": staff.contact.value if staff.contact else None,
        "active": staff.active,
    }


class SqlAlchemyStaffRepository:
    """スタッフの読み書きを担当する。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def has_tenant_accounts(self, corporation_id: CorporationId) -> bool:
        stmt = (
            select(auth_users_table.c.id)
            .where(auth_users_table.c.tenant_id == corporation_id.value)
            .limit(1)
        )
        return self._connection.execute(stmt).scalar_one_or_none() is not None

    def corporation_status(self, corporation_id: CorporationId) -> str | None:
        stmt = (
            select(corporations_table.c.status)
            .where(corporations_table.c.id == corporation_id.value)
            .with_for_update()
        )
        status: str | None = self._connection.execute(stmt).scalar_one_or_none()
        return status

    def list_for(self, corporation_id: CorporationId) -> tuple[Staff, ...]:
        stmt = (
            select(staff_table)
            .where(staff_table.c.corporation_id == corporation_id.value)
            .order_by(staff_table.c.family_name, staff_table.c.given_name, staff_table.c.id)
        )
        return tuple(map(_restore, self._connection.execute(stmt).mappings()))

    def get(self, corporation_id: CorporationId, staff_id: StaffId) -> Staff | None:
        stmt = select(staff_table).where(
            staff_table.c.corporation_id == corporation_id.value,
            staff_table.c.id == staff_id.value,
        )
        row = self._connection.execute(stmt).mappings().one_or_none()
        return _restore(row) if row is not None else None

    def get_by_user(self, corporation_id: CorporationId, user_id: UserId) -> Staff | None:
        stmt = select(staff_table).where(
            staff_table.c.corporation_id == corporation_id.value,
            staff_table.c.user_id == user_id.value,
        )
        row = self._connection.execute(stmt).mappings().one_or_none()
        return _restore(row) if row is not None else None

    def add(self, staff: Staff) -> None:
        self._connection.execute(
            insert(staff_table).values(
                id=staff.id.value,
                corporation_id=staff.corporation_id.value,
                user_id=staff.user_id.value,
                **_profile(staff),
            )
        )

    def save(self, staff: Staff) -> None:
        self._connection.execute(
            update(staff_table)
            .where(
                staff_table.c.id == staff.id.value,
                staff_table.c.corporation_id == staff.corporation_id.value,
            )
            .values(**_profile(staff))
        )
