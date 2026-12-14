"""薬剤師異動届出の改訂テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0051_pharmacist_regulatory_notices"
down_revision = "0050_retention_export_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pharmacist_regulatory_notice_revisions",
        sa.Column("notice_id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("staff_id", sa.Text(), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("movement_kind", sa.Text(), nullable=False),
        sa.Column("recipient_kind", sa.Text(), nullable=False),
        sa.Column("recipient", sa.Text(), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("submission_deadline", sa.Date(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("submission_copy", sa.JSON(), nullable=False),
        sa.Column("submitted_at", sa.Text(), nullable=True),
        sa.Column("accepted_at", sa.Text(), nullable=True),
        sa.Column("returned_at", sa.Text(), nullable=True),
        sa.Column("return_reason", sa.Text(), nullable=True),
        sa.Column("history", sa.JSON(), nullable=False),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.CheckConstraint(
            "movement_kind IN ('hire', 'resignation', 'transfer', 'managing_pharmacist_change')"
        ),
        sa.CheckConstraint(
            "recipient_kind IN ('regional_bureau', 'health_center', 'public_assistance', "
            "'independence_support', 'other')"
        ),
        sa.CheckConstraint("status IN ('preparing', 'submitted', 'accepted', 'returned')"),
        sa.CheckConstraint("submission_deadline >= effective_date"),
    )
    op.create_index(
        "idx_pharmacist_regulatory_notices",
        "pharmacist_regulatory_notice_revisions",
        ["store_id", "staff_id", "notice_id", "recorded_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_pharmacist_regulatory_notices",
        table_name="pharmacist_regulatory_notice_revisions",
    )
    op.drop_table("pharmacist_regulatory_notice_revisions")
