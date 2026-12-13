"""スタッフの休業・復職記録テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0044_staff_leave_and_return"
down_revision = "0043_group_assessments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "staff_leave_revisions",
        sa.Column("record_id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("staff_id", sa.Text(), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("start_date", sa.Text(), nullable=False),
        sa.Column("end_date", sa.Text(), nullable=True),
        sa.Column("return_date", sa.Text(), nullable=True),
        sa.Column("return_store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.CheckConstraint("category IN ('maternity', 'childcare', 'caregiving')"),
        sa.CheckConstraint("end_date IS NULL OR start_date <= end_date"),
        sa.CheckConstraint("return_date IS NULL OR start_date <= return_date"),
        sa.CheckConstraint(
            "(return_date IS NULL AND return_store_id IS NULL) OR "
            "(return_date IS NOT NULL AND return_store_id IS NOT NULL)"
        ),
    )
    op.create_index(
        "idx_staff_leave_revisions",
        "staff_leave_revisions",
        ["staff_id", "record_id", "recorded_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_staff_leave_revisions",
        table_name="staff_leave_revisions",
    )
    op.drop_table("staff_leave_revisions")
