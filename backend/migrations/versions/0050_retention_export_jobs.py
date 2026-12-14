"""法定保存データ出力・保管管理（CORP-E06）の出力手続テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0050_retention_export_jobs"
down_revision = "0049_medication_history_extensions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "retention_export_jobs",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("corporation_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("retention_until", sa.Date(), nullable=False),
        sa.Column("custodian_name", sa.Text(), nullable=False),
        sa.Column("record_types", sa.Text(), nullable=False),
        sa.Column("manifest_builders", sa.JSON(), nullable=False),
        sa.Column("record_counts", sa.JSON(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column(
            "storage_contract_confirmed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("approved_by", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.Text(), nullable=True),
        sa.Column("exported_at", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("handed_over_at", sa.Text(), nullable=True),
        sa.Column("received_by", sa.Text(), nullable=True),
        sa.Column("received_at", sa.Text(), nullable=True),
        sa.Column("restore_verified_by", sa.Text(), nullable=True),
        sa.Column("restore_verified_at", sa.Text(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "status IN ('preparing', 'approved', 'exported', 'handed_over', 'received', 'restored')"
        ),
        sa.CheckConstraint(
            "(status = 'preparing' AND approved_by IS NULL AND approved_at IS NULL "
            "AND exported_at IS NULL) OR "
            "(status = 'approved' AND approved_by IS NOT NULL AND approved_at IS NOT NULL "
            "AND exported_at IS NULL) OR "
            "(status IN ('exported', 'handed_over', 'received', 'restored') "
            "AND approved_by IS NOT NULL AND approved_at IS NOT NULL "
            "AND exported_at IS NOT NULL AND idempotency_key IS NOT NULL)"
        ),
    )
    op.create_index(
        "idx_retention_exports_corporation",
        "retention_export_jobs",
        ["corporation_id", "id"],
    )
    op.create_index(
        "idx_retention_exports_status",
        "retention_export_jobs",
        ["status", "id"],
    )
    op.create_table(
        "retention_export_scopes",
        sa.Column(
            "export_id", sa.Text(), sa.ForeignKey("retention_export_jobs.id"), nullable=False
        ),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.PrimaryKeyConstraint("export_id", "store_id"),
    )
    op.create_index(
        "idx_retention_export_scopes_store",
        "retention_export_scopes",
        ["store_id", "export_id"],
    )
    op.create_table(
        "retention_export_idempotency",
        sa.Column("idempotency_key", sa.Text(), primary_key=True, nullable=False),
        sa.Column(
            "export_id", sa.Text(), sa.ForeignKey("retention_export_jobs.id"), nullable=False
        ),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_table(
        "retention_export_receipts",
        sa.Column(
            "export_id", sa.Text(), sa.ForeignKey("retention_export_jobs.id"), nullable=False
        ),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.Column("event", sa.Text(), nullable=False),
        sa.Column("actor_user_id", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("export_id", "recorded_at"),
        sa.CheckConstraint("event IN ('handed_over', 'received', 'restored')"),
    )
    op.create_index(
        "idx_retention_export_receipts_lookup",
        "retention_export_receipts",
        ["export_id", "recorded_at"],
    )
    op.create_table(
        "retention_export_revisions",
        sa.Column(
            "export_id", sa.Text(), sa.ForeignKey("retention_export_jobs.id"), nullable=False
        ),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("approved_by", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.Text(), nullable=True),
        sa.Column("exported_at", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("handed_over_at", sa.Text(), nullable=True),
        sa.Column("received_by", sa.Text(), nullable=True),
        sa.Column("received_at", sa.Text(), nullable=True),
        sa.Column("restore_verified_by", sa.Text(), nullable=True),
        sa.Column("restore_verified_at", sa.Text(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("export_id", "recorded_at"),
        sa.CheckConstraint(
            "status IN ('preparing', 'approved', 'exported', 'handed_over', 'received', 'restored')"
        ),
    )
    op.create_index(
        "idx_retention_export_revisions_lookup",
        "retention_export_revisions",
        ["export_id", "recorded_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_retention_export_revisions_lookup", table_name="retention_export_revisions")
    op.drop_table("retention_export_revisions")
    op.drop_index("idx_retention_export_receipts_lookup", table_name="retention_export_receipts")
    op.drop_table("retention_export_receipts")
    op.drop_table("retention_export_idempotency")
    op.drop_index("idx_retention_export_scopes_store", table_name="retention_export_scopes")
    op.drop_table("retention_export_scopes")
    op.drop_index("idx_retention_exports_status", table_name="retention_export_jobs")
    op.drop_index("idx_retention_exports_corporation", table_name="retention_export_jobs")
    op.drop_table("retention_export_jobs")
