"""勤務予定・実績の追記専用改訂テーブル。"""

import sqlalchemy as sa
from alembic import op

revision = "0023_staff_work_revisions"
down_revision = "0022_staff_appointments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """勤務改訂と記録時点照会用のインデックスを作成する。"""
    op.create_table(
        "staff_work_revisions",
        sa.Column("work_id", sa.Text(), primary_key=True),
        sa.Column("recorded_at", sa.Text(), primary_key=True),
        sa.Column("staff_id", sa.Text(), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("starts_at", sa.Text(), nullable=False),
        sa.Column("ends_at", sa.Text(), nullable=False),
        sa.Column("breaks", sa.JSON(), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column("correction_reason", sa.Text()),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.CheckConstraint("starts_at < ends_at"),
        sa.CheckConstraint("kind IN ('planned', 'actual')"),
        sa.CheckConstraint("NOT confirmed OR kind = 'actual'"),
    )
    op.create_index(
        "idx_staff_work_revisions",
        "staff_work_revisions",
        ["staff_id", "work_id", "recorded_at"],
    )


def downgrade() -> None:
    """勤務履歴のあるスキーマの降格を拒否する。"""
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.execute(sa.text("LOCK TABLE staff_work_revisions IN ACCESS EXCLUSIVE MODE"))
    elif connection.dialect.name == "sqlite":
        connection.execute(sa.text("UPDATE staff_work_revisions SET kind = kind WHERE 0"))
    table = sa.table("staff_work_revisions")
    if connection.scalar(sa.select(sa.literal(1)).select_from(table).limit(1)) is not None:
        raise RuntimeError("勤務履歴があるため、ダウングレードはできません。")
    op.drop_table("staff_work_revisions")
