"""施設基準の要件版・外部実績・適合性評価・行政届出の追記テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0046_facility_standard_notifications"
down_revision = "0045_family_pharmacist_assessments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "facility_standard_requirement_versions",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("regime_version", sa.Text(), nullable=False),
        sa.Column("standard_code", sa.Text(), nullable=False),
        sa.Column("applicable_from", sa.Date(), nullable=False),
        sa.Column("applicable_to", sa.Date(), nullable=True),
        sa.CheckConstraint("applicable_to IS NULL OR applicable_from <= applicable_to"),
    )
    op.create_table(
        "facility_standard_external_summaries",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("target_period_start", sa.Date(), nullable=False),
        sa.Column("target_period_end", sa.Date(), nullable=False),
        sa.Column("source_note", sa.Text(), nullable=False),
        sa.Column("confirmed_at", sa.Text(), nullable=False),
        sa.Column("summary_values", sa.JSON(), nullable=False),
        sa.CheckConstraint("target_period_start <= target_period_end"),
    )
    op.create_index(
        "idx_facility_external_summaries_store",
        "facility_standard_external_summaries",
        ["store_id", "id"],
    )
    op.create_table(
        "facility_compliance_assessments",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column(
            "requirement_version_id",
            sa.Text(),
            sa.ForeignKey("facility_standard_requirement_versions.id"),
            nullable=False,
        ),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column("assessed_at", sa.Text(), nullable=False),
        sa.Column("assessed_by", sa.Text(), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("external_summary_id", sa.Text(), nullable=True),
        sa.Column(
            "group_assessment_id",
            sa.Text(),
            sa.ForeignKey("group_assessments.id"),
            nullable=True,
        ),
        sa.Column("verified_evidence_ids", sa.JSON(), nullable=False),
        sa.CheckConstraint("result IN ('satisfied', 'insufficient', 'indeterminate')"),
    )
    op.create_index(
        "idx_facility_compliance_assessments",
        "facility_compliance_assessments",
        ["store_id", "requirement_version_id", "id"],
    )
    op.create_table(
        "facility_standard_notification_revisions",
        sa.Column("notification_id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column(
            "requirement_version_id",
            sa.Text(),
            sa.ForeignKey("facility_standard_requirement_versions.id"),
            nullable=False,
        ),
        sa.Column("assessment_id", sa.Text(), nullable=True),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("applicable_from", sa.Date(), nullable=True),
        sa.Column("applicable_to", sa.Date(), nullable=True),
        sa.Column("submitted_at", sa.Text(), nullable=True),
        sa.Column("confirmed_at", sa.Text(), nullable=True),
        sa.Column("withdrawn_at", sa.Text(), nullable=True),
        sa.Column("history", sa.JSON(), nullable=False),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.CheckConstraint("kind IN ('new', 'change', 'withdrawal')"),
        sa.CheckConstraint(
            "status IN ('preparing', 'submitted', 'confirmed', 'correcting', 'withdrawn')"
        ),
        sa.CheckConstraint("applicable_to IS NULL OR applicable_from IS NOT NULL"),
        sa.CheckConstraint("applicable_to IS NULL OR applicable_from <= applicable_to"),
    )
    op.create_index(
        "idx_facility_standard_notifications",
        "facility_standard_notification_revisions",
        ["store_id", "notification_id", "recorded_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_facility_standard_notifications",
        table_name="facility_standard_notification_revisions",
    )
    op.drop_table("facility_standard_notification_revisions")
    op.drop_index(
        "idx_facility_compliance_assessments",
        table_name="facility_compliance_assessments",
    )
    op.drop_table("facility_compliance_assessments")
    op.drop_index(
        "idx_facility_external_summaries_store",
        table_name="facility_standard_external_summaries",
    )
    op.drop_table("facility_standard_external_summaries")
    op.drop_table("facility_standard_requirement_versions")
