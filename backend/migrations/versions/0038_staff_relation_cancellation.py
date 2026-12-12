"""配属・所属契約の取消を表す cancelled 列を改訂履歴に追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0038_staff_relation_cancellation"
down_revision = "0037_drop_staff_schedule_grants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """既存改訂を有効扱いとする cancelled 列を追加する。"""
    op.add_column(
        "staff_relation_revisions",
        sa.Column("cancelled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    """cancelled 列を削除する。"""
    op.drop_column("staff_relation_revisions", "cancelled")
