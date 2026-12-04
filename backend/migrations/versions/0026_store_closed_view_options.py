"""閉店・休止店舗の閲覧契約オプションテーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0026_store_closed_view_options"
down_revision = "0025_tenant_permissions_and_job_titles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tenant_store_view_options",
        sa.Column(
            "store_id", sa.Text(), sa.ForeignKey("stores.id"), primary_key=True, nullable=False
        ),
        sa.Column(
            "closed_store_view_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("updated_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("tenant_store_view_options")
