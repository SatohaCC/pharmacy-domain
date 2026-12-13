"""包括的監査ログ（Append-only 保護トリガー付き）・定期レビュー記録・代行入力カラムを追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0040_comprehensive_audit_logs"
down_revision = "0039_tenant_last_store_visits"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tenant_audit_logs",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("actor_user_id", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("on_behalf_of_user_id", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.Column("operation_type", sa.Text(), nullable=False),
        sa.Column("resource_type", sa.Text(), nullable=False),
        sa.Column("resource_id", sa.Text(), nullable=True),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("patient_id", sa.Text(), nullable=True),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("before_summary", sa.JSON(none_as_null=True), nullable=True),
        sa.Column("after_summary", sa.JSON(none_as_null=True), nullable=True),
        sa.Column("anomaly_flags", sa.JSON(), nullable=False),
        sa.Column("occurred_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "operation_type IN ('login', 'logout', 'read', 'search', 'create', 'update', "
            "'confirm', 'export', 'permission_change', 'maintenance')",
            name="ck_tenant_audit_logs_operation_type",
        ),
        sa.CheckConstraint(
            "outcome IN ('success', 'denied', 'failure')",
            name="ck_tenant_audit_logs_outcome",
        ),
    )
    op.create_index(
        "idx_tenant_audit_logs_tenant_occurred",
        "tenant_audit_logs",
        ["tenant_id", sa.text("occurred_at DESC"), "id"],
    )
    op.create_index(
        "idx_tenant_audit_logs_tenant_actor",
        "tenant_audit_logs",
        ["tenant_id", "actor_user_id", sa.text("occurred_at DESC")],
    )

    op.create_table(
        "tenant_audit_review_records",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("reviewer_user_id", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("period_from", sa.Text(), nullable=False),
        sa.Column("period_to", sa.Text(), nullable=False),
        sa.Column("summary_note", sa.Text(), nullable=False),
        sa.Column("reviewed_at", sa.Text(), nullable=False),
        sa.CheckConstraint("period_from <= period_to", name="ck_tenant_audit_review_period"),
    )
    op.create_index(
        "idx_tenant_audit_review_records_tenant",
        "tenant_audit_review_records",
        ["tenant_id", sa.text("reviewed_at DESC"), "id"],
    )

    op.add_column(
        "care_events",
        sa.Column("draft_on_behalf_of_user_id", sa.Text(), nullable=True),
    )

    # DB レベルの Append-only 改ざん・削除防止トリガーを方言ごとに作成する。
    bind = op.get_bind()
    dialect = bind.dialect.name
    if dialect == "sqlite":
        op.execute(
            """
            CREATE TRIGGER trg_tenant_audit_logs_no_update
            BEFORE UPDATE ON tenant_audit_logs
            BEGIN
                SELECT RAISE(ABORT, 'tenant_audit_logs is append-only');
            END;
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_tenant_audit_logs_no_delete
            BEFORE DELETE ON tenant_audit_logs
            BEGIN
                SELECT RAISE(ABORT, 'tenant_audit_logs is append-only');
            END;
            """
        )
    elif dialect == "postgresql":
        op.execute(
            """
            CREATE OR REPLACE FUNCTION prevent_tenant_audit_logs_mutation()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'tenant_audit_logs is append-only';
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_tenant_audit_logs_no_mutation
            BEFORE UPDATE OR DELETE ON tenant_audit_logs
            FOR EACH ROW
            EXECUTE FUNCTION prevent_tenant_audit_logs_mutation();
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    if dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_tenant_audit_logs_no_update;")
        op.execute("DROP TRIGGER IF EXISTS trg_tenant_audit_logs_no_delete;")
    elif dialect == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_tenant_audit_logs_no_mutation ON tenant_audit_logs;")
        op.execute("DROP FUNCTION IF EXISTS prevent_tenant_audit_logs_mutation();")

    with op.batch_alter_table("care_events") as batch_op:
        batch_op.drop_column("draft_on_behalf_of_user_id")

    op.drop_index(
        "idx_tenant_audit_review_records_tenant", table_name="tenant_audit_review_records"
    )
    op.drop_table("tenant_audit_review_records")
    op.drop_index("idx_tenant_audit_logs_tenant_actor", table_name="tenant_audit_logs")
    op.drop_index("idx_tenant_audit_logs_tenant_occurred", table_name="tenant_audit_logs")
    op.drop_table("tenant_audit_logs")
