"""管理薬剤師就任を記録日時付きの改訂として追記する。"""

import sqlalchemy as sa
from alembic import op

revision = "0022_staff_appointments"
down_revision = "0021_staff_schedule_access"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """管理薬剤師の就任改訂テーブルを作成する。"""
    op.create_table(
        "staff_appointment_revisions",
        sa.Column("appointment_id", sa.Text(), primary_key=True),
        sa.Column("recorded_at", sa.Text(), primary_key=True),
        sa.Column("staff_id", sa.Text(), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date()),
        sa.Column("tenure_from", sa.Date(), nullable=False),
        sa.Column("tenure_to", sa.Date()),
        sa.Column("weekly_hours", sa.Text(), nullable=False),
        sa.Column("declaration", sa.Text(), nullable=False),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
        sa.CheckConstraint("tenure_to IS NULL OR tenure_from < tenure_to"),
        sa.CheckConstraint("declaration IN ('unreported', 'declared', 'confirmed')"),
    )
    op.create_index(
        "idx_staff_appointment_revisions",
        "staff_appointment_revisions",
        ["staff_id", "appointment_id", "recorded_at"],
    )


def downgrade() -> None:
    """就任記録が残るデータベースの降格を拒否する。"""
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.execute(
            sa.text("LOCK TABLE staff_appointment_revisions IN ACCESS EXCLUSIVE MODE")
        )
    elif connection.dialect.name == "sqlite":
        connection.execute(
            sa.text("UPDATE staff_appointment_revisions SET declaration = declaration WHERE 0")
        )
    table = sa.table("staff_appointment_revisions")
    if connection.scalar(sa.select(sa.literal(1)).select_from(table).limit(1)) is not None:
        raise RuntimeError("就任履歴があるため、ダウングレードはできません。")
    op.drop_table("staff_appointment_revisions")
