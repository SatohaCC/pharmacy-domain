"""auth_users テーブルに日付単位のアカウント有効期限 valid_until を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0029_auth_user_valid_until"
down_revision = "0028_corporation_key"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """auth_users.valid_until カラムを追加する（NULL 許可＝無期限）。"""
    op.add_column("auth_users", sa.Column("valid_until", sa.Date(), nullable=True))


def downgrade() -> None:
    """auth_users.valid_until カラムを削除する。"""
    op.drop_column("auth_users", "valid_until")
