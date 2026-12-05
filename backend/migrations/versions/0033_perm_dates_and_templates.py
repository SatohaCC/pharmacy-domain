"""操作権限の有効期間（valid_from/valid_to）と初期職種テンプレート拡張を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0033_perm_dates_and_templates"
down_revision = "0032_statutory_posts"
branch_labels = None
depends_on = None

_NEW_JOB_TITLE_CHECK = (
    "system_key IS NULL OR system_key IN "
    "('pharmacist', 'clerk', 'dietitian', 'dispensing_assistant')"
)
_OLD_JOB_TITLE_CHECK = "system_key IS NULL OR system_key IN ('pharmacist', 'clerk')"

_NEW_JOB_TITLE_ARGS = (
    sa.CheckConstraint(_NEW_JOB_TITLE_CHECK),
    sa.UniqueConstraint("tenant_id", "name", name="uq_tenant_job_titles_name"),
    sa.UniqueConstraint("id", "tenant_id", name="uq_tenant_job_titles_id_tenant"),
)
_OLD_JOB_TITLE_ARGS = (
    sa.CheckConstraint(_OLD_JOB_TITLE_CHECK),
    sa.UniqueConstraint("tenant_id", "name", name="uq_tenant_job_titles_name"),
    sa.UniqueConstraint("id", "tenant_id", name="uq_tenant_job_titles_id_tenant"),
)

_PERM_RANGE_CHECK = "valid_from IS NULL OR valid_to IS NULL OR valid_from <= valid_to"


def upgrade() -> None:
    """tenant_operation_permissions に日付期間、tenant_job_titles に新初期職種キーを追加する。"""
    op.add_column("tenant_operation_permissions", sa.Column("valid_from", sa.Date(), nullable=True))
    op.add_column("tenant_operation_permissions", sa.Column("valid_to", sa.Date(), nullable=True))

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.create_check_constraint(
            "ck_tenant_op_perms_valid_range",
            "tenant_operation_permissions",
            _PERM_RANGE_CHECK,
        )
        inspector = sa.inspect(bind)
        for item in inspector.get_check_constraints("tenant_job_titles"):
            name = item.get("name")
            sqltext = str(item.get("sqltext") or "")
            if name and "system_key" in sqltext:
                op.drop_constraint(name, "tenant_job_titles", type_="check")
        op.create_check_constraint(
            "ck_tenant_job_titles_system_key",
            "tenant_job_titles",
            _NEW_JOB_TITLE_CHECK,
        )
    else:
        op.drop_index("uq_tenant_job_titles_system_key", table_name="tenant_job_titles")
        op.drop_index("idx_tenant_job_titles_tenant", table_name="tenant_job_titles")
        with op.batch_alter_table(
            "tenant_job_titles", recreate="always", table_args=_NEW_JOB_TITLE_ARGS
        ):
            pass
        op.create_index("idx_tenant_job_titles_tenant", "tenant_job_titles", ["tenant_id"])
        op.create_index(
            "uq_tenant_job_titles_system_key",
            "tenant_job_titles",
            ["tenant_id", "system_key"],
            unique=True,
            sqlite_where=sa.text("system_key IS NOT NULL"),
        )


def downgrade() -> None:
    """追加カラムと拡張職種キー制約を元に戻す。"""
    op.execute(
        sa.text(
            "UPDATE tenant_job_titles SET system_key = NULL "
            "WHERE system_key IN ('dietitian', 'dispensing_assistant')"
        )
    )
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.drop_constraint("ck_tenant_job_titles_system_key", "tenant_job_titles", type_="check")
        op.create_check_constraint(
            "ck_tenant_job_titles_system_key",
            "tenant_job_titles",
            _OLD_JOB_TITLE_CHECK,
        )
        op.drop_constraint(
            "ck_tenant_op_perms_valid_range",
            "tenant_operation_permissions",
            type_="check",
        )
    else:
        op.drop_index("uq_tenant_job_titles_system_key", table_name="tenant_job_titles")
        op.drop_index("idx_tenant_job_titles_tenant", table_name="tenant_job_titles")
        with op.batch_alter_table(
            "tenant_job_titles", recreate="always", table_args=_OLD_JOB_TITLE_ARGS
        ):
            pass
        op.create_index("idx_tenant_job_titles_tenant", "tenant_job_titles", ["tenant_id"])
        op.create_index(
            "uq_tenant_job_titles_system_key",
            "tenant_job_titles",
            ["tenant_id", "system_key"],
            unique=True,
            sqlite_where=sa.text("system_key IS NOT NULL"),
        )

    op.drop_column("tenant_operation_permissions", "valid_to")
    op.drop_column("tenant_operation_permissions", "valid_from")
