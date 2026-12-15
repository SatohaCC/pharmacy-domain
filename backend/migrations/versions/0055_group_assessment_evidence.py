"""同一グループ判定に確定根拠の保存先列を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0055_group_assessment_evidence"
down_revision = "0054_reimbursement_master_rollouts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "group_assessments",
        sa.Column("evidence", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("group_assessments", "evidence")
