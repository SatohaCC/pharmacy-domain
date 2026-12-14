"""薬局認定の改訂テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0053_pharmacy_recognitions"
down_revision = "0052_public_program_designations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pharmacy_recognition_revisions",
        sa.Column("recognition_id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("corporation_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("authority", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("predecessor_id", sa.Text(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.CheckConstraint(
            "kind IN ('regional_partnership', 'specialized_medical_partnership', "
            "'health_promotion_support', 'other')"
        ),
        sa.CheckConstraint("status IN ('application_pending', 'confirmed', 'revoked')"),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    )
    op.create_index(
        "idx_pharmacy_recognition_store_revision",
        "pharmacy_recognition_revisions",
        ["store_id", "recognition_id", "recorded_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_pharmacy_recognition_store_revision",
        table_name="pharmacy_recognition_revisions",
    )
    op.drop_table("pharmacy_recognition_revisions")
