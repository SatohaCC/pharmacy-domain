"""旧業務ロール（pharmacist/clerk）を廃止し、職種・管理者・直接操作権限・監査テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0025_tenant_permissions_and_job_titles"
down_revision = "0024_tenant_login_id"
branch_labels = None
depends_on = None

_NEW_ROLE_CHECK_SQL = (
    "(scope_type = 'vendor' AND tenant_id IS NULL AND "
    "role IN ('vendor_admin', 'vendor_member')) OR "
    "(scope_type = 'tenant' AND tenant_id IS NOT NULL AND "
    "role = 'tenant_admin')"
)

_OLD_ROLE_CHECK_SQL = (
    "(scope_type = 'vendor' AND tenant_id IS NULL AND "
    "role IN ('vendor_admin', 'vendor_member')) OR "
    "(scope_type = 'tenant' AND tenant_id IS NOT NULL AND "
    "role IN ('tenant_admin', 'pharmacist', 'clerk'))"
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


def upgrade() -> None:
    """旧法人ロールをリセットし、職種・店舗管理者・直接操作権限・監査テーブルを作成する。"""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # Alembic が32文字を超えるこのリビジョン ID を記録できるようにする。
        op.alter_column("alembic_version", "version_num", type_=sa.Text())

    op.execute(sa.text("DELETE FROM auth_role_assignments WHERE role IN ('pharmacist', 'clerk')"))

    if bind.dialect.name == "sqlite":
        op.drop_index("idx_auth_role_assignments_user_id", table_name="auth_role_assignments")
        with op.batch_alter_table(
            "auth_role_assignments", recreate="always", table_args=_NEW_AUTH_ROLE_CHECKS
        ):
            pass
        op.create_index("idx_auth_role_assignments_user_id", "auth_role_assignments", ["user_id"])
    else:
        op.create_check_constraint(
            "ck_auth_role_assignments_no_legacy_roles",
            "auth_role_assignments",
            _NEW_ROLE_CHECK_SQL,
        )

    op.create_table(
        "tenant_job_titles",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("system_key", sa.Text(), nullable=True),
        sa.Column("default_operations", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint("system_key IS NULL OR system_key IN ('pharmacist', 'clerk')"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_tenant_job_titles_name"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_tenant_job_titles_id_tenant"),
    )
    op.create_index("idx_tenant_job_titles_tenant", "tenant_job_titles", ["tenant_id"])
    op.create_index(
        "uq_tenant_job_titles_system_key",
        "tenant_job_titles",
        ["tenant_id", "system_key"],
        unique=True,
        sqlite_where=sa.text("system_key IS NOT NULL"),
        postgresql_where=sa.text("system_key IS NOT NULL"),
    )

    op.create_table(
        "tenant_account_job_titles",
        sa.Column("user_id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("job_title_id", sa.Text(), nullable=False),
        sa.Column("assigned_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("assigned_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id", "tenant_id"],
            ["auth_users.id", "auth_users.tenant_id"],
            name="fk_tenant_account_job_titles_user",
        ),
        sa.ForeignKeyConstraint(
            ["job_title_id", "tenant_id"],
            ["tenant_job_titles.id", "tenant_job_titles.tenant_id"],
            name="fk_tenant_account_job_titles_title",
        ),
    )
    op.create_index(
        "idx_tenant_account_job_titles_job_title",
        "tenant_account_job_titles",
        ["job_title_id"],
    )

    op.create_table(
        "tenant_store_admins",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("granted_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("granted_at", sa.Text(), nullable=False),
        sa.Column("revoked_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.Column("revoked_at", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id", "tenant_id"],
            ["auth_users.id", "auth_users.tenant_id"],
            name="fk_tenant_store_admins_user",
        ),
    )
    op.create_index(
        "idx_tenant_store_admins_user",
        "tenant_store_admins",
        ["user_id", "revoked_at"],
    )
    op.create_index(
        "uq_tenant_store_admins_active",
        "tenant_store_admins",
        ["tenant_id", "user_id", "store_id"],
        unique=True,
        sqlite_where=sa.text("revoked_at IS NULL"),
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    op.create_table(
        "tenant_operation_permissions",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("operation", sa.Text(), nullable=False),
        sa.Column("target_scope", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("conditions", sa.JSON(), nullable=False),
        sa.Column("granted_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("granted_at", sa.Text(), nullable=False),
        sa.Column("revoked_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.Column("revoked_at", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id", "tenant_id"],
            ["auth_users.id", "auth_users.tenant_id"],
            name="fk_tenant_operation_permissions_user",
        ),
        sa.CheckConstraint(
            "operation IN ('medication_history_read', 'medication_history_write', "
            "'medication_history_confirm', 'store_settings_manage', 'personal_settings_manage')"
        ),
        sa.CheckConstraint(
            "(operation = 'personal_settings_manage' AND target_scope = 'self' "
            "AND store_id IS NULL) OR (operation <> 'personal_settings_manage' "
            "AND target_scope = 'store' AND store_id IS NOT NULL)"
        ),
    )
    op.create_index(
        "idx_tenant_op_perms_user",
        "tenant_operation_permissions",
        ["user_id", "revoked_at"],
    )
    op.create_index(
        "uq_tenant_op_perms_active_store",
        "tenant_operation_permissions",
        ["tenant_id", "user_id", "operation", "store_id"],
        unique=True,
        sqlite_where=sa.text("revoked_at IS NULL AND store_id IS NOT NULL"),
        postgresql_where=sa.text("revoked_at IS NULL AND store_id IS NOT NULL"),
    )
    op.create_index(
        "uq_tenant_op_perms_active_self",
        "tenant_operation_permissions",
        ["tenant_id", "user_id", "operation"],
        unique=True,
        sqlite_where=sa.text("revoked_at IS NULL AND store_id IS NULL"),
        postgresql_where=sa.text("revoked_at IS NULL AND store_id IS NULL"),
    )

    op.create_table(
        "tenant_permission_audit_logs",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("actor_user_id", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("target_user_id", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("permission", sa.Text(), nullable=False),
        sa.Column("target_scope", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("conditions", sa.JSON(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.Text(), nullable=False),
        sa.CheckConstraint("action IN ('grant', 'revoke')"),
        sa.CheckConstraint("target_scope IN ('corporation', 'store', 'self')"),
        sa.CheckConstraint(
            "permission IN ('medication_history_read', 'medication_history_write', "
            "'medication_history_confirm', 'store_settings_manage', "
            "'personal_settings_manage', 'corporation_admin', 'store_admin')"
        ),
    )
    op.create_index(
        "idx_tenant_permission_audit_logs_tenant",
        "tenant_permission_audit_logs",
        ["tenant_id", sa.text("occurred_at DESC"), "id"],
    )


def downgrade() -> None:
    """新設テーブルを削除し auth_role_assignments の旧チェック制約へ戻す。"""
    op.drop_index(
        "idx_tenant_permission_audit_logs_tenant", table_name="tenant_permission_audit_logs"
    )
    op.drop_table("tenant_permission_audit_logs")

    op.drop_index("uq_tenant_op_perms_active_self", table_name="tenant_operation_permissions")
    op.drop_index("uq_tenant_op_perms_active_store", table_name="tenant_operation_permissions")
    op.drop_index("idx_tenant_op_perms_user", table_name="tenant_operation_permissions")
    op.drop_table("tenant_operation_permissions")

    op.drop_index("uq_tenant_store_admins_active", table_name="tenant_store_admins")
    op.drop_index("idx_tenant_store_admins_user", table_name="tenant_store_admins")
    op.drop_table("tenant_store_admins")

    op.drop_index("idx_tenant_account_job_titles_job_title", table_name="tenant_account_job_titles")
    op.drop_table("tenant_account_job_titles")

    op.drop_index("uq_tenant_job_titles_system_key", table_name="tenant_job_titles")
    op.drop_index("idx_tenant_job_titles_tenant", table_name="tenant_job_titles")
    op.drop_table("tenant_job_titles")

    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        op.drop_index("idx_auth_role_assignments_user_id", table_name="auth_role_assignments")
        with op.batch_alter_table(
            "auth_role_assignments", recreate="always", table_args=_OLD_AUTH_ROLE_CHECKS
        ):
            pass
        op.create_index("idx_auth_role_assignments_user_id", "auth_role_assignments", ["user_id"])
    else:
        op.execute(
            sa.text(
                "ALTER TABLE auth_role_assignments "
                "DROP CONSTRAINT IF EXISTS ck_auth_role_assignments_no_legacy_roles"
            )
        )
