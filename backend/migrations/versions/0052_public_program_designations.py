"""公費負担医療・労災・介護指定の改訂テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0052_public_program_designations"
down_revision = "0051_pharmacist_regulatory_notices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "public_program_designation_revisions",
        sa.Column("designation_id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("corporation_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("number", sa.Text(), nullable=False),
        sa.Column("authority", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column("predecessor_id", sa.Text(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.CheckConstraint(
            "kind IN ('public_assistance', 'independence_support_mental', "
            "'independence_support_rehabilitation', 'independence_support_development', "
            "'intractable_disease', 'tuberculosis', 'workers_compensation', "
            "'long_term_care', 'other')"
        ),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    )
    op.create_index(
        "idx_public_program_designation_store_revision",
        "public_program_designation_revisions",
        ["store_id", "designation_id", "recorded_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_public_program_designation_store_revision",
        table_name="public_program_designation_revisions",
    )
    op.drop_table("public_program_designation_revisions")
