"""auth_role_assignments と tenant_permission_audit_logs に法人一般者ロールを追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0031_corp_viewer_role"
down_revision = "0030_must_change_password"
branch_labels = None
depends_on = None

_NEW_ROLE_CHECK_SQL = (
    "(scope_type = 'vendor' AND tenant_id IS NULL AND "
    "role IN ('vendor_admin', 'vendor_member')) "
    "OR (scope_type = 'tenant' AND tenant_id IS NOT NULL AND "
    "role IN ('tenant_admin', 'tenant_viewer'))"
)

_OLD_ROLE_CHECK_SQL = (
    "(scope_type = 'vendor' AND tenant_id IS NULL AND "
    "role IN ('vendor_admin', 'vendor_member')) "
    "OR (scope_type = 'tenant' AND tenant_id IS NOT NULL AND "
    "role = 'tenant_admin')"
)

_NEW_AUTH_ROLE_CHECKS = (
    sa.CheckConstraint("scope_type IN ('vendor', 'tenant')"),
    sa.CheckConstraint(_NEW_ROLE_CHECK_SQL),
    sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
)

_OLD_AUTH_ROLE_CHECKS = (
    sa.CheckConstraint("scope_type IN ('vendor', 'tenant')"),
    sa.CheckConstraint(_OLD_ROLE_CHECK_SQL),
    sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
)

_NEW_AUDIT_PERMISSION_CHECK_SQL = (
    "permission IN ('medication_history_read', 'medication_history_write', "
    "'medication_history_confirm', 'store_settings_manage', "
    "'personal_settings_manage', 'corporation_admin', 'corporation_viewer', 'store_admin')"
)

_OLD_AUDIT_PERMISSION_CHECK_SQL = (
    "permission IN ('medication_history_read', 'medication_history_write', "
    "'medication_history_confirm', 'store_settings_manage', "
    "'personal_settings_manage', 'corporation_admin', 'store_admin')"
)

_NEW_AUDIT_LOG_CHECKS = (
    sa.CheckConstraint("action IN ('grant', 'revoke')"),
    sa.CheckConstraint("target_scope IN ('corporation', 'store', 'self')"),
    sa.CheckConstraint(_NEW_AUDIT_PERMISSION_CHECK_SQL),
)

_OLD_AUDIT_LOG_CHECKS = (
    sa.CheckConstraint("action IN ('grant', 'revoke')"),
    sa.CheckConstraint("target_scope IN ('corporation', 'store', 'self')"),
    sa.CheckConstraint(_OLD_AUDIT_PERMISSION_CHECK_SQL),
)


def _drop_postgres_check_constraints(
    bind: sa.Connection,
    table_name: str,
    needle: str,
) -> None:
    inspector = sa.inspect(bind)
    for item in inspector.get_check_constraints(table_name):
        name = item.get("name")
        sqltext = str(item.get("sqltext") or "")
        if name and needle in sqltext:
            op.drop_constraint(name, table_name, type_="check")


def upgrade() -> None:
    """tenant_viewer / corporation_viewer を許容するよう CHECK 制約を更新する。"""
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.drop_index("idx_auth_role_assignments_user_id", table_name="auth_role_assignments")
        with op.batch_alter_table(
            "auth_role_assignments", recreate="always", table_args=_NEW_AUTH_ROLE_CHECKS
        ):
            pass
        op.create_index("idx_auth_role_assignments_user_id", "auth_role_assignments", ["user_id"])

        op.drop_index(
            "idx_tenant_permission_audit_logs_tenant",
            table_name="tenant_permission_audit_logs",
        )
        with op.batch_alter_table(
            "tenant_permission_audit_logs", recreate="always", table_args=_NEW_AUDIT_LOG_CHECKS
        ):
            pass
        op.create_index(
            "idx_tenant_permission_audit_logs_tenant",
            "tenant_permission_audit_logs",
            ["tenant_id", sa.text("occurred_at DESC"), "id"],
        )
    else:
        _drop_postgres_check_constraints(bind, "auth_role_assignments", "tenant_admin")
        op.create_check_constraint(
            "ck_auth_role_assignments_scope_role",
            "auth_role_assignments",
            _NEW_ROLE_CHECK_SQL,
        )
        _drop_postgres_check_constraints(bind, "tenant_permission_audit_logs", "corporation_admin")
        op.create_check_constraint(
            "ck_tenant_permission_audit_logs_permission",
            "tenant_permission_audit_logs",
            _NEW_AUDIT_PERMISSION_CHECK_SQL,
        )


def downgrade() -> None:
    """tenant_viewer / corporation_viewer レコードを削除し旧 CHECK 制約へ戻す。"""
    op.execute(sa.text("DELETE FROM auth_role_assignments WHERE role = 'tenant_viewer'"))
    op.execute(
        sa.text("DELETE FROM tenant_permission_audit_logs WHERE permission = 'corporation_viewer'")
    )

    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.drop_index(
            "idx_tenant_permission_audit_logs_tenant",
            table_name="tenant_permission_audit_logs",
        )
        with op.batch_alter_table(
            "tenant_permission_audit_logs", recreate="always", table_args=_OLD_AUDIT_LOG_CHECKS
        ):
            pass
        op.create_index(
            "idx_tenant_permission_audit_logs_tenant",
            "tenant_permission_audit_logs",
            ["tenant_id", sa.text("occurred_at DESC"), "id"],
        )

        op.drop_index("idx_auth_role_assignments_user_id", table_name="auth_role_assignments")
        with op.batch_alter_table(
            "auth_role_assignments", recreate="always", table_args=_OLD_AUTH_ROLE_CHECKS
        ):
            pass
        op.create_index("idx_auth_role_assignments_user_id", "auth_role_assignments", ["user_id"])
    else:
        _drop_postgres_check_constraints(bind, "tenant_permission_audit_logs", "corporation_admin")
        op.create_check_constraint(
            "ck_tenant_permission_audit_logs_permission",
            "tenant_permission_audit_logs",
            _OLD_AUDIT_PERMISSION_CHECK_SQL,
        )
        _drop_postgres_check_constraints(bind, "auth_role_assignments", "tenant_admin")
        op.create_check_constraint(
            "ck_auth_role_assignments_scope_role",
            "auth_role_assignments",
            _OLD_ROLE_CHECK_SQL,
        )
