"""スタッフの資格更新・研修・地域活動実績テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0042_staff_professional_development"
down_revision = "0041_delegated_support_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "staff_professional_development_revisions",
        sa.Column("record_id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("staff_id", sa.Text(), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("organizer", sa.Text(), nullable=False),
        sa.Column("occurred_on", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Text(), nullable=False),
        sa.Column("valid_to", sa.Text(), nullable=True),
        sa.Column("evaluation_framework", sa.Text(), nullable=False),
        sa.Column("evidence_reference", sa.Text(), nullable=True),
        sa.Column("verification_status", sa.Text(), nullable=False),
        sa.Column("verified_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.Column("verified_at", sa.Text(), nullable=True),
        sa.Column("verification_note", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.CheckConstraint(
            "category IN ('certification_renewal', 'training', 'community_activity')"
        ),
        sa.CheckConstraint("verification_status IN ('unverified', 'verified', 'rejected')"),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
        sa.CheckConstraint(
            "(verification_status != 'verified') OR "
            "(evidence_reference IS NOT NULL AND verified_by IS NOT NULL "
            "AND verified_at IS NOT NULL)"
        ),
    )
    op.create_index(
        "idx_staff_prof_dev_revisions",
        "staff_professional_development_revisions",
        ["staff_id", "record_id", "recorded_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_staff_prof_dev_revisions",
        table_name="staff_professional_development_revisions",
    )
    op.drop_table("staff_professional_development_revisions")
