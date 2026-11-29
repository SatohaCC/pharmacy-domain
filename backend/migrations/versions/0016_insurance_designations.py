"""保険薬局指定の追記改訂テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0016_insurance_designations"
down_revision = "0015_facility_licenses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """指定情報、承継元、証明書確認、適用改訂を保持する。"""
    op.create_table(
        "insurance_designation_revisions",
        sa.Column("designation_id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("corporation_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("prefecture", sa.Text(), nullable=False),
        sa.Column("fee_schedule", sa.Text(), nullable=False),
        sa.Column("institution", sa.Text(), nullable=False),
        sa.Column("designated_on", sa.Date(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("predecessor_id", sa.Text(), nullable=True),
        sa.Column("certificate_at", sa.Text(), nullable=True),
        sa.Column("activated_at", sa.Text(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
        sa.CheckConstraint("activated_at IS NULL OR certificate_at IS NOT NULL"),
    )
    op.create_index(
        "idx_insurance_designation_store_revision",
        "insurance_designation_revisions",
        ["store_id", "designation_id", "recorded_at"],
    )


def downgrade() -> None:
    """保険薬局指定の改訂テーブルを削除する。"""
    op.drop_index(
        "idx_insurance_designation_store_revision", table_name="insurance_designation_revisions"
    )
    op.drop_table("insurance_designation_revisions")
