"""報酬算定上の同一グループ判定の追記テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0043_group_assessments"
down_revision = "0042_staff_professional_development"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "group_assessments",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("regime_version", sa.Text(), nullable=False),
        sa.Column("basis_date", sa.Date(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("confirmed_at", sa.Text(), nullable=True),
        sa.Column("confirmed_by", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.CheckConstraint("status IN ('draft', 'confirmed')"),
        sa.CheckConstraint(
            "(status = 'confirmed' AND confirmed_at IS NOT NULL) OR (status != 'confirmed')"
        ),
    )
    op.create_table(
        "group_assessment_targets",
        sa.Column(
            "assessment_id", sa.Text(), sa.ForeignKey("group_assessments.id"), nullable=False
        ),
        sa.Column("corporation_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.PrimaryKeyConstraint("assessment_id", "corporation_id"),
    )
    op.create_table(
        "group_assessment_members",
        sa.Column(
            "assessment_id", sa.Text(), sa.ForeignKey("group_assessments.id"), nullable=False
        ),
        sa.Column("corporation_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.PrimaryKeyConstraint("assessment_id", "corporation_id"),
    )
    op.create_table(
        "group_assessment_evidences",
        sa.Column(
            "assessment_id", sa.Text(), sa.ForeignKey("group_assessments.id"), nullable=False
        ),
        sa.Column("relation_id", sa.Text(), nullable=False),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.Column("source_corporation_id", sa.Text(), nullable=False),
        sa.Column("target_corporation_id", sa.Text(), nullable=False),
        sa.Column("relation_type", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.PrimaryKeyConstraint("assessment_id", "relation_id", "recorded_at"),
        sa.CheckConstraint("source_corporation_id <> target_corporation_id"),
        sa.CheckConstraint("relation_type IN ('parent_child', 'affiliate', 'fc_vc')"),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    )
    op.create_index(
        "idx_group_assessments_basis",
        "group_assessments",
        ["regime_version", "basis_date"],
    )
    op.create_index(
        "idx_group_assessment_targets_corp",
        "group_assessment_targets",
        ["corporation_id", "assessment_id"],
    )
    op.create_index(
        "idx_group_assessment_members_corp",
        "group_assessment_members",
        ["corporation_id", "assessment_id"],
    )


def downgrade() -> None:
    op.drop_index("idx_group_assessment_members_corp", table_name="group_assessment_members")
    op.drop_index("idx_group_assessment_targets_corp", table_name="group_assessment_targets")
    op.drop_index("idx_group_assessments_basis", table_name="group_assessments")
    op.drop_table("group_assessment_evidences")
    op.drop_table("group_assessment_members")
    op.drop_table("group_assessment_targets")
    op.drop_table("group_assessments")
