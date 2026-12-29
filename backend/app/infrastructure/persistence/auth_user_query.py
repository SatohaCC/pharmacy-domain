"""SQLAlchemy を用いた共通認証ユーザー参照系 QueryPort 実装。"""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import Engine, select

from app.application.auth.ports import AuthStoreAdminGrant
from app.domain.auth.entities import RoleAssignment, User
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.auth.value_objects import AffiliationType
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId
from app.infrastructure.persistence.auth_role_assignment_repository import row_to_role_assignment
from app.infrastructure.persistence.auth_user_repository import row_to_auth_user
from app.infrastructure.persistence.database import (
    auth_role_assignments_table,
    auth_users_table,
    corporations_table,
)
from app.infrastructure.persistence.tenant_access_repository import (
    SqlAlchemyTenantAccessRepository,
)


def _is_tenant_active(engine: Engine, tenant_id: str) -> bool:
    """法人の存続状態・利用状態がともに active であるかを返す。"""
    stmt = select(corporations_table.c.status, corporations_table.c.usage_status).where(
        corporations_table.c.id == tenant_id
    )
    with engine.connect() as connection:
        row = connection.execute(stmt).first()
    return row is not None and row[0] == "active" and row[1] == "active"


class SqlAlchemyAuthUserReadGateway:
    """AuthUserReadGateway の SQLAlchemy 実装。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def get_by_id(self, user_id: str) -> User | None:
        """ID でユーザーを取得する。"""
        stmt = select(auth_users_table).where(auth_users_table.c.id == user_id)
        with self._engine.connect() as connection:
            row = connection.execute(stmt).mappings().first()
            return row_to_auth_user(row) if row is not None else None

    def list_active_roles_for_user(self, user_id: str, now: datetime) -> Sequence[RoleAssignment]:
        """指定時点で有効なロール付与一覧を取得する。"""
        stmt = (
            select(auth_role_assignments_table)
            .where(
                auth_role_assignments_table.c.user_id == user_id,
                auth_role_assignments_table.c.revoked_at.is_(None),
            )
            .order_by(auth_role_assignments_table.c.granted_at.asc())
        )
        now_vo = AwareDatetime(now)
        with self._engine.connect() as connection:
            rows = connection.execute(stmt).mappings().all()
        return tuple(
            assignment
            for assignment in (row_to_role_assignment(row) for row in rows)
            if assignment.is_active_at(now_vo)
        )

    def list_by_affiliation(
        self,
        affiliation_type: AffiliationType,
        *,
        tenant_id: str | None = None,
    ) -> Sequence[User]:
        """指定所属のユーザー一覧を作成日時降順で取得する。"""
        stmt = select(auth_users_table).where(
            auth_users_table.c.affiliation_type == affiliation_type.value
        )
        if tenant_id is not None:
            stmt = stmt.where(auth_users_table.c.tenant_id == tenant_id)
        stmt = stmt.order_by(auth_users_table.c.created_at.desc())
        with self._engine.connect() as connection:
            rows = connection.execute(stmt).mappings().all()
            return tuple(row_to_auth_user(row) for row in rows)

    def list_active_roles_for_users(
        self, user_ids: Sequence[str], now: datetime
    ) -> Sequence[RoleAssignment]:
        """複数ユーザーの指定時点で有効なロール付与一覧を取得する。"""
        if not user_ids:
            return ()
        stmt = (
            select(auth_role_assignments_table)
            .where(
                auth_role_assignments_table.c.user_id.in_(list(user_ids)),
                auth_role_assignments_table.c.revoked_at.is_(None),
            )
            .order_by(auth_role_assignments_table.c.granted_at.asc())
        )
        now_vo = AwareDatetime(now)
        with self._engine.connect() as connection:
            rows = connection.execute(stmt).mappings().all()
        return tuple(
            assignment
            for assignment in (row_to_role_assignment(row) for row in rows)
            if assignment.is_active_at(now_vo)
        )

    def is_tenant_active(self, tenant_id: str) -> bool:
        """所属法人が存続中（active）かつ利用中（active）であるかを返す。"""
        return _is_tenant_active(self._engine, tenant_id)


class SqlAlchemyAuthorizationReadGateway:
    """AuthorizationReadGateway の SQLAlchemy 実装。

    書込トランザクションを開始せず、参照専用接続で認可情報を取得する。
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._users = SqlAlchemyAuthUserReadGateway(engine)

    def get_user(self, user_id: str) -> User | None:
        """ID でユーザーを取得する。"""
        return self._users.get_by_id(user_id)

    def list_active_roles_for_user(self, user_id: str, now: datetime) -> Sequence[RoleAssignment]:
        """指定時点で有効なロール付与一覧を取得する。"""
        return self._users.list_active_roles_for_user(user_id, now)

    def get_active_store_admin(
        self, tenant_id: str, user_id: str, store_id: str
    ) -> AuthStoreAdminGrant | None:
        """指定ユーザー・店舗の有効な店舗管理者権限を返す。"""
        with self._engine.connect() as connection:
            return SqlAlchemyTenantAccessRepository(connection).get_active_store_admin(
                TenantId(tenant_id), UserId(user_id), StoreId(store_id)
            )

    def list_active_store_admins_for_user(
        self, tenant_id: str, user_id: str
    ) -> Sequence[AuthStoreAdminGrant]:
        """指定ユーザーの有効な店舗管理者権限一覧を返す。"""
        with self._engine.connect() as connection:
            return SqlAlchemyTenantAccessRepository(connection).list_active_store_admins_for_user(
                TenantId(tenant_id), UserId(user_id)
            )


class SqlAlchemyTenantKeyResolver:
    """TenantKeyResolver の SQLAlchemy 実装。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def resolve_tenant_id_by_corporation_key(self, normalized_corporation_key: str) -> str | None:
        """正規化済み法人 Key から内部テナント ID を解決する。"""
        stmt = select(corporations_table.c.id).where(
            corporations_table.c.corporation_key == normalized_corporation_key
        )
        with self._engine.connect() as connection:
            value = connection.execute(stmt).scalar_one_or_none()
            return str(value) if value is not None else None

    def get_corporation_key_by_tenant_id(self, tenant_id: str) -> str | None:
        """内部テナント ID から正規化済み法人 Key を取得する。"""
        stmt = select(corporations_table.c.corporation_key).where(
            corporations_table.c.id == tenant_id
        )
        with self._engine.connect() as connection:
            value = connection.execute(stmt).scalar_one_or_none()
            return str(value) if value is not None else None

    def is_tenant_active(self, tenant_id: str) -> bool:
        """所属法人が存続中（active）かつ利用中（active）であるかを返す。"""
        return _is_tenant_active(self._engine, tenant_id)
