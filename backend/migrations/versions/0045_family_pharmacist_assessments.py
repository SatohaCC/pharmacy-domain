"""かかりつけ薬剤師要件評価の追記専用テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0045_family_pharmacist_assessments"
down_revision = "0044_staff_leave_and_return"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "family_pharmacist_assessment_revisions",
        sa.Column("assessment_id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("staff_id", sa.Text(), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("weekly_hours", sa.Text(), nullable=False),
        sa.Column("store_tenure_start", sa.Date(), nullable=False),
        sa.Column("experience_years", sa.Text(), nullable=False),
        sa.Column("certified_pharmacist_verified", sa.Boolean(), nullable=False),
        sa.Column("community_activity_verified", sa.Boolean(), nullable=False),
        sa.Column("full_time_average_tenure_years", sa.Text(), nullable=False),
        sa.Column("managing_pharmacist_tenure_years", sa.Text(), nullable=False),
        sa.Column("person_missing", sa.JSON(), nullable=False),
        sa.Column("store_missing", sa.JSON(), nullable=False),
        sa.Column("unverified_evidence_ids", sa.JSON(), nullable=False),
        sa.Column("tenure_basis", sa.Text(), nullable=False),
        sa.Column("finalized", sa.Boolean(), nullable=False),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
    )
    op.create_index(
        "idx_family_pharmacist_assessments",
        "family_pharmacist_assessment_revisions",
        ["staff_id", "assessment_id", "recorded_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_family_pharmacist_assessments",
        table_name="family_pharmacist_assessment_revisions",
    )
    op.drop_table("family_pharmacist_assessment_revisions")
