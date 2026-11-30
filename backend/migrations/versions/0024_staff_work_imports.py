"""外部勤務実績IDと元の実績改訂の対応を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0024_staff_work_imports"
down_revision = "0023_staff_work_revisions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """外部実績の再取込照合に使うテーブルを作成する。"""
    op.create_table(
        "staff_work_imports",
        sa.Column("corporation_id", sa.Text(), sa.ForeignKey("corporations.id"), primary_key=True),
        sa.Column("source", sa.Text(), primary_key=True),
        sa.Column("external_id", sa.Text(), primary_key=True),
        sa.Column("work_id", sa.Text(), nullable=False),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["work_id", "recorded_at"],
            ["staff_work_revisions.work_id", "staff_work_revisions.recorded_at"],
        ),
    )


def downgrade() -> None:
    """再取込の照合に使う記録があるデータベースの降格を拒否する。"""
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.execute(sa.text("LOCK TABLE staff_work_imports IN ACCESS EXCLUSIVE MODE"))
    elif connection.dialect.name == "sqlite":
        connection.execute(sa.text("UPDATE staff_work_imports SET source = source WHERE 0"))
    table = sa.table("staff_work_imports")
    if connection.scalar(sa.select(sa.literal(1)).select_from(table).limit(1)) is not None:
        raise RuntimeError("再取込の照合記録があるため、ダウングレードはできません。")
    op.drop_table("staff_work_imports")
