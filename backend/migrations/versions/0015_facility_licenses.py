"""店舗の行政許可世代の追記改訂テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0015_facility_licenses"
down_revision = "0014_store_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """許可情報、有効期間、期限、確認状態を保持する。"""
    op.create_table(
        "facility_license_revisions",
        sa.Column("license_id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("holder", sa.Text(), nullable=False),
        sa.Column("issuer", sa.Text(), nullable=False),
        sa.Column("number", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column("predecessor_id", sa.Text(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "kind IN ('pharmacy_opening', 'narcotics_retail', 'store_sales', 'other')"
        ),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
        sa.CheckConstraint("expires_on IS NULL OR valid_from <= expires_on"),
        sa.CheckConstraint("kind <> 'narcotics_retail' OR expires_on IS NOT NULL"),
    )
    op.create_index(
        "idx_facility_license_revisions_store",
        "facility_license_revisions",
        ["store_id", "license_id", "recorded_at"],
    )


def downgrade() -> None:
    """店舗の行政許可の改訂テーブルを削除する。"""
    op.drop_index("idx_facility_license_revisions_store", table_name="facility_license_revisions")
    op.drop_table("facility_license_revisions")
