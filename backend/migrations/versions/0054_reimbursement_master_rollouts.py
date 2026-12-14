"""算定用マスタ配信版と店舗別適用記録の改訂テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0054_reimbursement_master_rollouts"
down_revision = "0053_pharmacy_recognitions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reimbursement_master_rollouts",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("version", sa.Text(), nullable=False),
        sa.Column("region", sa.Text(), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("source_reference", sa.Text(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('drug_price', 'dispensing_fee', 'local_public', 'other')",
            name="ck_reimbursement_master_rollout_kind",
        ),
        sa.UniqueConstraint(
            "kind",
            "region",
            "version",
            name="uq_reimbursement_master_rollout_kind_region_version",
        ),
    )
    op.create_index(
        "idx_reimbursement_master_rollout_kind_region",
        "reimbursement_master_rollouts",
        ["kind", "region", "effective_date"],
    )
    op.create_table(
        "store_master_application_revisions",
        sa.Column("application_id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column(
            "rollout_id",
            sa.Text(),
            sa.ForeignKey("reimbursement_master_rollouts.id"),
            nullable=False,
        ),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("corporation_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("applied_at", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'applied', 'failed')",
            name="ck_store_master_application_status",
        ),
        sa.CheckConstraint(
            "(status = 'failed' AND failure_reason IS NOT NULL AND applied_at IS NULL) "
            "OR (status = 'applied' AND failure_reason IS NULL AND applied_at IS NOT NULL) "
            "OR (status = 'pending' AND failure_reason IS NULL AND applied_at IS NULL)",
            name="ck_store_master_application_status_fields",
        ),
    )
    op.create_index(
        "idx_store_master_application_rollout_revision",
        "store_master_application_revisions",
        ["rollout_id", "application_id", "recorded_at"],
    )
    op.create_index(
        "idx_store_master_application_store_revision",
        "store_master_application_revisions",
        ["store_id", "application_id", "recorded_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_store_master_application_store_revision",
        table_name="store_master_application_revisions",
    )
    op.drop_index(
        "idx_store_master_application_rollout_revision",
        table_name="store_master_application_revisions",
    )
    op.drop_table("store_master_application_revisions")
    op.drop_index(
        "idx_reimbursement_master_rollout_kind_region",
        table_name="reimbursement_master_rollouts",
    )
    op.drop_table("reimbursement_master_rollouts")
