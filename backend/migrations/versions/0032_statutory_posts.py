"""汎用の法定・責任者ポスト就任テーブル tenant_statutory_posts を作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0032_statutory_posts"
down_revision = "0031_corp_viewer_role"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """tenant_statutory_posts テーブルとアクティブ一意インデックスを作成する。"""
    op.create_table(
        "tenant_statutory_posts",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("post_type", sa.Text(), nullable=False),
        sa.Column("scope_type", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("staff_id", sa.Text(), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("appointed_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("appointed_at", sa.Text(), nullable=False),
        sa.Column("ended_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.Column("ended_at", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id", "tenant_id"],
            ["auth_users.id", "auth_users.tenant_id"],
            name="fk_tenant_statutory_posts_user",
        ),
        sa.CheckConstraint("scope_type IN ('corporation', 'store')"),
        sa.CheckConstraint(
            "(scope_type = 'corporation' AND store_id IS NULL) OR "
            "(scope_type = 'store' AND store_id IS NOT NULL)"
        ),
        sa.CheckConstraint("valid_to IS NULL OR valid_from <= valid_to"),
    )
    op.create_index(
        "idx_tenant_statutory_posts_tenant",
        "tenant_statutory_posts",
        ["tenant_id", "post_type", "ended_at"],
    )
    op.create_index(
        "uq_tenant_statutory_posts_active_corp",
        "tenant_statutory_posts",
        ["tenant_id", "post_type"],
        unique=True,
        sqlite_where=sa.text("ended_at IS NULL AND store_id IS NULL"),
        postgresql_where=sa.text("ended_at IS NULL AND store_id IS NULL"),
    )
    op.create_index(
        "uq_tenant_statutory_posts_active_store",
        "tenant_statutory_posts",
        ["tenant_id", "post_type", "store_id"],
        unique=True,
        sqlite_where=sa.text("ended_at IS NULL AND store_id IS NOT NULL"),
        postgresql_where=sa.text("ended_at IS NULL AND store_id IS NOT NULL"),
    )


def downgrade() -> None:
    """tenant_statutory_posts テーブルとインデックスを削除する。"""
    op.drop_index("uq_tenant_statutory_posts_active_store", table_name="tenant_statutory_posts")
    op.drop_index("uq_tenant_statutory_posts_active_corp", table_name="tenant_statutory_posts")
    op.drop_index("idx_tenant_statutory_posts_tenant", table_name="tenant_statutory_posts")
    op.drop_table("tenant_statutory_posts")
