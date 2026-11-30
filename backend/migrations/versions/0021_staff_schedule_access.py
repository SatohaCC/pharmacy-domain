"""店舗の営業時間を更新できるスタッフ権限を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0021_staff_schedule_access"
down_revision = "0020_staff_qualifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """営業時間更新権限の付与・取消履歴テーブルを作成する。"""
    op.create_table(
        "staff_schedule_grants",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("staff_id", sa.Text(), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("ownership_start", sa.Date(), nullable=False),
        sa.Column("granted_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("granted_at", sa.Text(), nullable=False),
    )
    op.create_index(
        "idx_staff_schedule_grants",
        "staff_schedule_grants",
        ["staff_id", "store_id", "ownership_start"],
    )

    op.create_table(
        "staff_schedule_revocations",
        sa.Column(
            "grant_id", sa.Text(), sa.ForeignKey("staff_schedule_grants.id"), primary_key=True
        ),
        sa.Column("revoked_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("revoked_at", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    """付与または取消の履歴があるデータベースの降格を拒否する。"""
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.execute(sa.text("LOCK TABLE staff_schedule_grants IN ACCESS EXCLUSIVE MODE"))
    elif connection.dialect.name == "sqlite":
        connection.execute(sa.text("UPDATE staff_schedule_grants SET id = id WHERE 0"))
    table = sa.table("staff_schedule_grants")
    if connection.scalar(sa.select(sa.literal(1)).select_from(table).limit(1)) is not None:
        raise RuntimeError("営業時間更新権限の履歴を保持するため、降格できません。")
    op.drop_table("staff_schedule_revocations")
    op.drop_index("idx_staff_schedule_grants", table_name="staff_schedule_grants")
    op.drop_table("staff_schedule_grants")
