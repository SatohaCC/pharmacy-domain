"""SQLAlchemy を用いた AuthUserRepository 実装。"""

from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import Connection, and_, func, insert, select, update
from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import IntegrityError

from app.domain.auth.entities import User
from app.domain.auth.exceptions import DuplicateUserEmailError, DuplicateUserLoginIdError
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.auth.primitives import PasswordHash, UserDisplayName, UserEmail, UserLoginId
from app.domain.auth.value_objects import AffiliationType, AuthScope, UserStatus
from app.domain.foundation.primitives import AwareDatetime
from app.infrastructure.persistence.database import auth_users_table


def _parse_valid_until(raw: object) -> date | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    return date.fromisoformat(str(raw))


def row_to_auth_user(row: RowMapping) -> User:
    """DB レコードを User エンティティへ復元する。"""
    affiliation_type = AffiliationType(str(row["affiliation_type"]))
    tenant_raw = row["tenant_id"]
    email_raw = row["email"]
    login_id_raw = row["login_id"]
    created_by_raw = row["created_by"]
    affiliation = AuthScope(
        scope_type=affiliation_type,
        tenant_id=TenantId(str(tenant_raw)) if tenant_raw is not None else None,
    )
    return User(
        id=UserId(str(row["id"])),
        email=UserEmail.parse(str(email_raw)) if email_raw is not None else None,
        login_id=UserLoginId.parse(str(login_id_raw)) if login_id_raw is not None else None,
        display_name=UserDisplayName(str(row["display_name"])),
        affiliation=affiliation,
        status=UserStatus(str(row["status"])),
        password_hash=PasswordHash(str(row["password_hash"])),
        created_at=AwareDatetime.parse(str(row["created_at"])),
        updated_at=AwareDatetime.parse(str(row["updated_at"])),
        created_by=UserId(str(created_by_raw)) if created_by_raw is not None else None,
        valid_until=_parse_valid_until(row["valid_until"]),
        must_change_password=bool(row["must_change_password"]),
        token_version=int(row["token_version"]),
    )


class SqlAlchemyAuthUserRepository:
    """SQLAlchemy Core による User 永続化リポジトリ。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def count_by_affiliation(self, affiliation_type: AffiliationType) -> int:
        """指定所属種別の登録済みユーザー数を返す。"""
        stmt = (
            select(func.count())
            .select_from(auth_users_table)
            .where(auth_users_table.c.affiliation_type == affiliation_type.value)
        )
        return int(self._connection.execute(stmt).scalar_one())

    def get_by_id(self, user_id: UserId) -> User | None:
        """ID でユーザーを取得する。"""
        stmt = select(auth_users_table).where(auth_users_table.c.id == user_id.value)
        row = self._connection.execute(stmt).mappings().first()
        return row_to_auth_user(row) if row is not None else None

    def list_by_ids(self, user_ids: Sequence[UserId]) -> dict[UserId, User]:
        """複数 ID のユーザーを一括取得する。"""
        if not user_ids:
            return {}
        stmt = select(auth_users_table).where(
            auth_users_table.c.id.in_([uid.value for uid in user_ids])
        )
        rows = self._connection.execute(stmt).mappings().all()
        return {user.id: user for user in (row_to_auth_user(row) for row in rows)}

    def get_by_email_in_scope(self, email: UserEmail, scope: AuthScope) -> User | None:
        """指定スコープ内でメールアドレスが一致するユーザーを取得する。"""
        if scope.scope_type == AffiliationType.VENDOR:
            condition = and_(
                auth_users_table.c.affiliation_type == AffiliationType.VENDOR.value,
                auth_users_table.c.email == email.value,
            )
        else:
            assert scope.tenant_id is not None
            condition = and_(
                auth_users_table.c.affiliation_type == AffiliationType.TENANT.value,
                auth_users_table.c.tenant_id == scope.tenant_id.value,
                auth_users_table.c.email == email.value,
            )
        stmt = select(auth_users_table).where(condition)
        row = self._connection.execute(stmt).mappings().first()
        return row_to_auth_user(row) if row is not None else None

    def get_by_login_id_in_tenant(self, login_id: UserLoginId, tenant_id: TenantId) -> User | None:
        """指定法人テナント内でログイン用ユーザーIDが一致するユーザーを取得する。"""
        stmt = select(auth_users_table).where(
            and_(
                auth_users_table.c.affiliation_type == AffiliationType.TENANT.value,
                auth_users_table.c.tenant_id == tenant_id.value,
                auth_users_table.c.login_id == login_id.value,
            )
        )
        row = self._connection.execute(stmt).mappings().first()
        return row_to_auth_user(row) if row is not None else None

    def add(self, user: User) -> None:
        """新しいユーザーを INSERT する。"""
        stmt = insert(auth_users_table).values(
            id=user.id.value,
            email=user.email.value if user.email is not None else None,
            login_id=user.login_id.value if user.login_id is not None else None,
            display_name=user.display_name.value,
            affiliation_type=user.affiliation.scope_type.value,
            tenant_id=user.affiliation.tenant_id.value if user.affiliation.tenant_id else None,
            status=user.status.value,
            password_hash=user.password_hash.value,
            created_by=user.created_by.value if user.created_by is not None else None,
            created_at=user.created_at.value.isoformat(),
            updated_at=user.updated_at.value.isoformat(),
            valid_until=user.valid_until,
            must_change_password=user.must_change_password,
            token_version=user.token_version,
        )
        try:
            self._connection.execute(stmt)
        except IntegrityError as exc:
            if user.affiliation.scope_type == AffiliationType.TENANT:
                raise DuplicateUserLoginIdError(
                    "このユーザーIDはすでに登録されています。",
                    code="DUPLICATE_USER_LOGIN_ID",
                    details={"field": "login_id"},
                ) from exc
            raise DuplicateUserEmailError(
                "このメールアドレスのユーザーは既に登録されています。",
                code="DUPLICATE_VENDOR_EMAIL",
                details={"field": "email"},
            ) from exc

    def save(self, user: User) -> None:
        """既存ユーザーの変更を保存する。"""
        stmt = (
            update(auth_users_table)
            .where(auth_users_table.c.id == user.id.value)
            .values(
                display_name=user.display_name.value,
                status=user.status.value,
                password_hash=user.password_hash.value,
                updated_at=user.updated_at.value.isoformat(),
                valid_until=user.valid_until,
                must_change_password=user.must_change_password,
                token_version=user.token_version,
            )
        )
        self._connection.execute(stmt)
