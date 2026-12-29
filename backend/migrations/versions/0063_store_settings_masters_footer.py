"""店舗設定のマスタ・フッター表示設定列を追加する（#824）。"""

import sqlalchemy as sa
from alembic import op

revision = "0063_store_settings_masters_footer"
down_revision = "0062_patient_detail_profile"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """設定改訂と個人設定へ JSON 列を追加する。既存行は未設定（NULL）のまま。"""
    op.add_column("care_settings_revisions", sa.Column("store_masters", sa.JSON(), nullable=True))
    op.add_column("care_settings_revisions", sa.Column("footer_display", sa.JSON(), nullable=True))
    op.add_column("care_personal_settings", sa.Column("footer_display", sa.JSON(), nullable=True))


def downgrade() -> None:
    """追加した JSON 列を削除する。"""
    op.drop_column("care_personal_settings", "footer_display")
    op.drop_column("care_settings_revisions", "footer_display")
    op.drop_column("care_settings_revisions", "store_masters")
