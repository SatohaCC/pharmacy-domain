"""店舗の連絡先・営業日時・掲示確認の追記改訂テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0014_store_operations"
down_revision = "0013_store_locations_and_brands"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """店舗運用情報の効力日と記録時点を保持する。"""
    op.create_table(
        "store_operation_revisions",
        sa.Column(
            "store_id", sa.Text(), sa.ForeignKey("stores.id"), primary_key=True, nullable=False
        ),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.CheckConstraint("kind IN ('contact', 'schedule', 'postings')"),
    )
    op.create_index(
        "idx_store_operation_revisions_effective",
        "store_operation_revisions",
        ["store_id", "kind", "valid_from", "recorded_at"],
    )


def downgrade() -> None:
    """店舗運用情報の改訂テーブルを削除する。"""
    op.drop_index("idx_store_operation_revisions_effective", table_name="store_operation_revisions")
    op.drop_table("store_operation_revisions")
