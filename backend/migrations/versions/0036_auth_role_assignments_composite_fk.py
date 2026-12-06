"""auth_role_assignments に 1ユーザー1所属の複合外部キー制約を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0036_auth_role_assignments_composite_fk"
down_revision = "0035_vendor_default_job_titles"
branch_labels = None
depends_on = None

_ROLE_CHECK_SQL = (
    "(scope_type = 'vendor' AND tenant_id IS NULL AND "
    "role IN ('vendor_admin', 'vendor_member')) "
    "OR (scope_type = 'tenant' AND tenant_id IS NOT NULL AND "
    "role IN ('tenant_admin', 'tenant_viewer'))"
)

_BASE_TABLE_ARGS = (
    sa.CheckConstraint("scope_type IN ('vendor', 'tenant')"),
    sa.CheckConstraint(_ROLE_CHECK_SQL),
    sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
)


def upgrade() -> None:
    """auth_users の複合ユニーク制約と auth_role_assignments の複合外部キーを追加する。"""
    op.create_index(
        "uq_auth_users_id_affiliation",
        "auth_users",
        ["id", "affiliation_type"],
        unique=True,
    )
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.create_foreign_key(
            "fk_auth_role_assignments_user_scope",
            "auth_role_assignments",
            "auth_users",
            ["user_id", "scope_type"],
            ["id", "affiliation_type"],
        )
        op.create_foreign_key(
            "fk_auth_role_assignments_user_tenant",
            "auth_role_assignments",
            "auth_users",
            ["user_id", "tenant_id"],
            ["id", "tenant_id"],
        )
    else:
        op.drop_index("idx_auth_role_assignments_user_id", table_name="auth_role_assignments")
        with op.batch_alter_table(
            "auth_role_assignments",
            recreate="always",
            table_args=_BASE_TABLE_ARGS,
        ) as batch_op:
            batch_op.create_foreign_key(
                "fk_auth_role_assignments_user_scope",
                "auth_users",
                ["user_id", "scope_type"],
                ["id", "affiliation_type"],
            )
            batch_op.create_foreign_key(
                "fk_auth_role_assignments_user_tenant",
                "auth_users",
                ["user_id", "tenant_id"],
                ["id", "tenant_id"],
            )
        op.create_index(
            "idx_auth_role_assignments_user_id",
            "auth_role_assignments",
            ["user_id"],
        )


def downgrade() -> None:
    """追加した複合外部キーと複合ユニーク制約を削除する。"""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.drop_constraint(
            "fk_auth_role_assignments_user_tenant",
            "auth_role_assignments",
            type_="foreignkey",
        )
        op.drop_constraint(
            "fk_auth_role_assignments_user_scope",
            "auth_role_assignments",
            type_="foreignkey",
        )
    else:
        op.drop_index("idx_auth_role_assignments_user_id", table_name="auth_role_assignments")
        with op.batch_alter_table(
            "auth_role_assignments",
            recreate="always",
            table_args=_BASE_TABLE_ARGS,
        ) as batch_op:
            batch_op.drop_constraint("fk_auth_role_assignments_user_tenant", type_="foreignkey")
            batch_op.drop_constraint("fk_auth_role_assignments_user_scope", type_="foreignkey")
        op.create_index(
            "idx_auth_role_assignments_user_id",
            "auth_role_assignments",
            ["user_id"],
        )
    op.drop_index("uq_auth_users_id_affiliation", table_name="auth_users")
