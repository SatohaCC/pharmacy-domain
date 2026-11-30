"""法人スタッフとテナントアカウントの対応を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0018_staff"
down_revision = "0017_corporation_store_brands"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """スタッフを保存するテーブルを追加する。"""
    op.create_index("uq_auth_users_id_tenant", "auth_users", ["id", "tenant_id"], unique=True)
    op.create_table(
        "staff",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("corporation_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("family_name", sa.Text(), nullable=False),
        sa.Column("given_name", sa.Text(), nullable=False),
        sa.Column("contact", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_staff_user"),
        sa.ForeignKeyConstraint(
            ["user_id", "corporation_id"],
            ["auth_users.id", "auth_users.tenant_id"],
            name="fk_staff_user_tenant",
        ),
    )
    op.create_index("idx_staff_corporation", "staff", ["corporation_id"])


def downgrade() -> None:
    """スタッフを保存するテーブルを削除する。"""
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.execute(sa.text("LOCK TABLE staff IN ACCESS EXCLUSIVE MODE"))
    elif connection.dialect.name == "sqlite":
        # 状態を変えずに書き込みロックを取得し、空の確認と削除の間に登録されるのを防ぐ。
        connection.execute(sa.text("UPDATE staff SET active = active WHERE 0"))
    if connection.execute(sa.text("SELECT 1 FROM staff LIMIT 1")).first() is not None:
        raise RuntimeError(
            "スタッフが登録されているため、認証との対応を失うダウングレードはできません。"
        )
    op.drop_table("staff")
    op.drop_index("uq_auth_users_id_tenant", table_name="auth_users")
