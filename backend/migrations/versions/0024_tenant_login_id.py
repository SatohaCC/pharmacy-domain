"""法人ユーザーのログイン用ユーザーID（login_id）を追加し email を任意化する。"""

import sqlalchemy as sa
from alembic import op

revision = "0024_tenant_login_id"
down_revision = "0023_staff_work_revisions"
branch_labels = None
depends_on = None

_AFFILIATION_IDENTIFIERS_CHECK_SQL = (
    "(affiliation_type = 'vendor' AND tenant_id IS NULL "
    "AND email IS NOT NULL AND login_id IS NULL) "
    "OR "
    "(affiliation_type = 'tenant' AND tenant_id IS NOT NULL AND login_id IS NOT NULL)"
)

_AUTH_USERS_CHECKS = (
    sa.CheckConstraint("affiliation_type IN ('vendor', 'tenant')"),
    sa.CheckConstraint(_AFFILIATION_IDENTIFIERS_CHECK_SQL),
    sa.CheckConstraint("status IN ('active', 'disabled')"),
)

_OLD_AUTH_USERS_CHECKS = (
    sa.CheckConstraint("affiliation_type IN ('vendor', 'tenant')"),
    sa.CheckConstraint(
        "(affiliation_type = 'vendor' AND tenant_id IS NULL) OR "
        "(affiliation_type = 'tenant' AND tenant_id IS NOT NULL)"
    ),
    sa.CheckConstraint("status IN ('active', 'disabled')"),
)


def upgrade() -> None:
    """login_id カラム追加・既存メール移行・email 任意化・テナント単位一意制約を行う。"""
    op.add_column("auth_users", sa.Column("login_id", sa.Text(), nullable=True))
    op.execute(
        sa.text(
            "UPDATE auth_users "
            "SET login_id = trim(lower(email)) "
            "WHERE affiliation_type = 'tenant' AND login_id IS NULL"
        )
    )
    op.drop_index("uq_auth_users_tenant_email", table_name="auth_users")

    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.drop_index("uq_auth_users_id_tenant", table_name="auth_users")
        op.drop_index("uq_auth_users_vendor_email", table_name="auth_users")
        op.drop_index("idx_auth_users_created_at", table_name="auth_users")
        with op.batch_alter_table(
            "auth_users", recreate="always", table_args=_AUTH_USERS_CHECKS
        ) as batch_op:
            batch_op.alter_column("email", existing_type=sa.Text(), nullable=True)
        op.create_index("idx_auth_users_created_at", "auth_users", [sa.text("created_at DESC")])
        op.create_index(
            "uq_auth_users_vendor_email",
            "auth_users",
            ["email"],
            unique=True,
            sqlite_where=sa.text("affiliation_type = 'vendor'"),
        )
        op.create_index("uq_auth_users_id_tenant", "auth_users", ["id", "tenant_id"], unique=True)
    else:
        op.alter_column("auth_users", "email", existing_type=sa.Text(), nullable=True)
        op.create_check_constraint(
            "ck_auth_users_affiliation_identifiers",
            "auth_users",
            _AFFILIATION_IDENTIFIERS_CHECK_SQL,
        )

    op.create_index(
        "uq_auth_users_tenant_login_id",
        "auth_users",
        ["tenant_id", "login_id"],
        unique=True,
        sqlite_where=sa.text("affiliation_type = 'tenant'"),
        postgresql_where=sa.text("affiliation_type = 'tenant'"),
    )


def downgrade() -> None:
    """login_id を削除し、email 必須・テナント単位メール一意制約へ戻す。"""
    bind = op.get_bind()
    if (
        bind.execute(sa.text("SELECT 1 FROM auth_users WHERE email IS NULL LIMIT 1")).first()
        is not None
    ):
        raise RuntimeError("email が未設定の法人ユーザーが存在するためダウングレードできません。")

    op.drop_index("uq_auth_users_tenant_login_id", table_name="auth_users")

    if bind.dialect.name == "sqlite":
        op.drop_index("uq_auth_users_id_tenant", table_name="auth_users")
        op.drop_index("uq_auth_users_vendor_email", table_name="auth_users")
        op.drop_index("idx_auth_users_created_at", table_name="auth_users")
        with op.batch_alter_table(
            "auth_users", recreate="always", table_args=_OLD_AUTH_USERS_CHECKS
        ) as batch_op:
            batch_op.drop_column("login_id")
            batch_op.alter_column("email", existing_type=sa.Text(), nullable=False)
        op.create_index("idx_auth_users_created_at", "auth_users", [sa.text("created_at DESC")])
        op.create_index(
            "uq_auth_users_vendor_email",
            "auth_users",
            ["email"],
            unique=True,
            sqlite_where=sa.text("affiliation_type = 'vendor'"),
        )
        op.create_index("uq_auth_users_id_tenant", "auth_users", ["id", "tenant_id"], unique=True)
    else:
        op.drop_constraint("ck_auth_users_affiliation_identifiers", "auth_users", type_="check")
        op.drop_column("auth_users", "login_id")
        op.alter_column("auth_users", "email", existing_type=sa.Text(), nullable=False)

    op.create_index(
        "uq_auth_users_tenant_email",
        "auth_users",
        ["tenant_id", "email"],
        unique=True,
        sqlite_where=sa.text("affiliation_type = 'tenant'"),
        postgresql_where=sa.text("affiliation_type = 'tenant'"),
    )
