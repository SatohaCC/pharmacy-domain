"""二重管理となっていた staff_schedule_grants / revocations テーブルを廃止する。"""

import sqlalchemy as sa
from alembic import op

revision = "0037_drop_staff_schedule_grants"
down_revision = "0036_auth_role_assignments_composite_fk"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """営業時間更新権限の個別付与・取消テーブルを削除する。"""
    op.drop_table("staff_schedule_revocations")
    op.drop_index("idx_staff_schedule_grants", table_name="staff_schedule_grants")
    op.drop_table("staff_schedule_grants")


def downgrade() -> None:
    """旧営業時間更新権限の付与・取消テーブルを復元する。"""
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
