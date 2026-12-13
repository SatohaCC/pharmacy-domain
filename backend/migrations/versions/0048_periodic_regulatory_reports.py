"""定期行政報告の改訂テーブルと医療安全点検記録テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0048_periodic_regulatory_reports"
down_revision = "0047_data_successions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "periodic_regulatory_report_revisions",
        sa.Column("report_id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("target_period_start", sa.Date(), nullable=False),
        sa.Column("target_period_end", sa.Date(), nullable=False),
        sa.Column("submission_deadline", sa.Date(), nullable=False),
        sa.Column("recipient", sa.Text(), nullable=False),
        sa.Column("submission_copy", sa.JSON(), nullable=False),
        sa.Column("submitted_at", sa.Text(), nullable=True),
        sa.Column("accepted_at", sa.Text(), nullable=True),
        sa.Column("returned_at", sa.Text(), nullable=True),
        sa.Column("return_reason", sa.Text(), nullable=True),
        sa.Column("history", sa.JSON(), nullable=False),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.CheckConstraint("kind IN ('g_mis', 'narcotics_annual', 'july_periodic')"),
        sa.CheckConstraint("status IN ('preparing', 'submitted', 'accepted', 'returned')"),
        sa.CheckConstraint("target_period_start <= target_period_end"),
        sa.CheckConstraint("submission_deadline >= target_period_start"),
    )
    op.create_index(
        "idx_periodic_regulatory_reports",
        "periodic_regulatory_report_revisions",
        ["store_id", "report_id", "recorded_at"],
    )
    op.create_table(
        "medical_safety_inspections",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("target_period_start", sa.Date(), nullable=False),
        sa.Column("target_period_end", sa.Date(), nullable=False),
        sa.Column("inspected_at", sa.Text(), nullable=False),
        sa.Column("inspected_by", sa.Text(), nullable=False),
        sa.Column("guideline_ref", sa.Text(), nullable=False),
        sa.Column("procedure_refs", sa.JSON(), nullable=False),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.CheckConstraint("target_period_start <= target_period_end"),
    )
    op.create_index(
        "idx_medical_safety_inspections_store",
        "medical_safety_inspections",
        ["store_id", "id"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_medical_safety_inspections_store",
        table_name="medical_safety_inspections",
    )
    op.drop_table("medical_safety_inspections")
    op.drop_index(
        "idx_periodic_regulatory_reports",
        table_name="periodic_regulatory_report_revisions",
    )
    op.drop_table("periodic_regulatory_report_revisions")
