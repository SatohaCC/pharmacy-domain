"""スタッフの SQLAlchemy 永続化。"""

from datetime import date

from sqlalchemy import Connection, RowMapping, insert, select, update

from app.application.staff.contracts import VendorTenantUserSummary
from app.domain.auth.identifiers import UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.entities import Staff
from app.domain.staff.identifiers import StaffId
from app.domain.staff.primitives import StaffContact, StaffNamePart
from app.infrastructure.persistence.database import (
    auth_users_table,
    corporations_table,
    staff_relation_revisions_table,
    staff_table,
    tenant_operation_permissions_table,
    tenant_store_admins_table,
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

    def search_vendor_tenant_users(
        self,
        *,
        as_of_day: date,
        q: str | None = None,
        corporation_id: str | None = None,
        store_id: str | None = None,
    ) -> tuple[VendorTenantUserSummary, ...]:
        stmt = (
            select(
                staff_table.c.id.label("staff_id"),
                staff_table.c.user_id,
                staff_table.c.corporation_id,
                corporations_table.c.name.label("corporation_name"),
                corporations_table.c.corporation_key,
                auth_users_table.c.login_id,
                auth_users_table.c.email,
                staff_table.c.family_name,
                staff_table.c.given_name,
                staff_table.c.active,
                auth_users_table.c.valid_until,
            )
            .select_from(
                staff_table.join(
                    auth_users_table,
                    staff_table.c.user_id == auth_users_table.c.id,
                ).join(
                    corporations_table,
                    staff_table.c.corporation_id == corporations_table.c.id,
                )
            )
            .order_by(
                corporations_table.c.name,
                staff_table.c.family_name,
                staff_table.c.given_name,
                staff_table.c.id,
            )
        )
        if corporation_id:
            stmt = stmt.where(staff_table.c.corporation_id == corporation_id)

        rows = list(self._connection.execute(stmt).mappings())
        if not rows:
            return ()

        staff_ids = [row["staff_id"] for row in rows]
        user_ids = [row["user_id"] for row in rows]
        stores_by_user: dict[str, set[str]] = {uid: set() for uid in user_ids}
        stores_by_staff: dict[str, set[str]] = {sid: set() for sid in staff_ids}

        admin_rows = self._connection.execute(
            select(
                tenant_store_admins_table.c.user_id,
                tenant_store_admins_table.c.store_id,
            ).where(
                tenant_store_admins_table.c.user_id.in_(user_ids),
                tenant_store_admins_table.c.revoked_at.is_(None),
            )
        ).mappings()
        for row in admin_rows:
            stores_by_user.setdefault(row["user_id"], set()).add(row["store_id"])

        perm_rows = self._connection.execute(
            select(
                tenant_operation_permissions_table.c.user_id,
                tenant_operation_permissions_table.c.store_id,
                tenant_operation_permissions_table.c.valid_from,
                tenant_operation_permissions_table.c.valid_to,
            ).where(
                tenant_operation_permissions_table.c.user_id.in_(user_ids),
                tenant_operation_permissions_table.c.revoked_at.is_(None),
                tenant_operation_permissions_table.c.store_id.is_not(None),
            )
        ).mappings()
        for row in perm_rows:
            if row["store_id"] is None:
                continue
            p_from = (
                date.fromisoformat(row["valid_from"])
                if isinstance(row["valid_from"], str)
                else row["valid_from"]
            )
            p_to = (
                date.fromisoformat(row["valid_to"])
                if isinstance(row["valid_to"], str)
                else row["valid_to"]
            )
            if (p_from is None or p_from <= as_of_day) and (p_to is None or as_of_day <= p_to):
                stores_by_user.setdefault(row["user_id"], set()).add(row["store_id"])

        relation_rows = self._connection.execute(
            select(
                staff_relation_revisions_table.c.relation_id,
                staff_relation_revisions_table.c.staff_id,
                staff_relation_revisions_table.c.store_id,
                staff_relation_revisions_table.c.valid_from,
                staff_relation_revisions_table.c.valid_to,
                staff_relation_revisions_table.c.cancelled,
            )
            .where(staff_relation_revisions_table.c.staff_id.in_(staff_ids))
            .order_by(
                staff_relation_revisions_table.c.relation_id,
                staff_relation_revisions_table.c.recorded_at,
            )
        ).mappings()
        latest_relation_store: dict[str, tuple[str, str | None, str, str | None, bool]] = {}
        for row in relation_rows:
            latest_relation_store[row["relation_id"]] = (
                row["staff_id"],
                row["store_id"],
                row["valid_from"],
                row["valid_to"],
                bool(row["cancelled"]),
            )
        for (
            rel_staff_id,
            rel_store_id,
            rel_from,
            rel_to,
            rel_cancelled,
        ) in latest_relation_store.values():
            if rel_store_id is None or rel_cancelled:
                continue
            period = EffectiveDateRange(
                date.fromisoformat(rel_from),
                date.fromisoformat(rel_to) if rel_to is not None else None,
            )
            if period.contains(as_of_day):
                stores_by_staff.setdefault(rel_staff_id, set()).add(rel_store_id)

        needle = q.strip().lower() if q else ""
        results: list[VendorTenantUserSummary] = []
        for row in rows:
            combined_stores = tuple(
                sorted(
                    stores_by_user.get(row["user_id"], set())
                    | stores_by_staff.get(row["staff_id"], set())
                )
            )
            if store_id and store_id not in combined_stores:
                continue
            if needle:
                haystacks = (
                    row["family_name"] or "",
                    row["given_name"] or "",
                    f"{row['family_name'] or ''} {row['given_name'] or ''}",
                    row["login_id"] or "",
                    row["email"] or "",
                    row["corporation_name"] or "",
                    row["corporation_key"] or "",
                )
                if not any(needle in value.lower() for value in haystacks):
                    continue
            raw_valid_until = row["valid_until"]
            valid_until: date | None = (
                date.fromisoformat(raw_valid_until)
                if isinstance(raw_valid_until, str)
                else raw_valid_until
            )
            results.append(
                VendorTenantUserSummary(
                    staff_id=row["staff_id"],
                    user_id=row["user_id"],
                    corporation_id=row["corporation_id"],
                    corporation_name=row["corporation_name"],
                    corporation_key=row["corporation_key"],
                    login_id=row["login_id"],
                    email=row["email"],
                    family_name=row["family_name"],
                    given_name=row["given_name"],
                    active=bool(row["active"]),
                    valid_until=valid_until,
                    store_ids=combined_stores,
                )
            )
        return tuple(results)
