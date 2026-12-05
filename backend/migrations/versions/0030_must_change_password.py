"""auth_users テーブルに初回パスワード変更強制フラグ must_change_password を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0030_must_change_password"
down_revision = "0029_auth_user_valid_until"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """auth_users.must_change_password と token_version カラムを追加する。"""
    op.add_column(
        "auth_users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "auth_users",
        sa.Column(
            "token_version",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )


def downgrade() -> None:
    """auth_users.token_version と must_change_password カラムを削除する。"""
    op.drop_column("auth_users", "token_version")
    op.drop_column("auth_users", "must_change_password")
