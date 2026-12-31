"""NSIPS 取込台帳テーブル作成（#975）。

受信ファイルごとに生データ・処理状態・対象受付・失敗理由を保持する。
(tenant_id, store_id, file_id, operation) の一意制約で再送を冪等に扱う。
生データ保持期間 (retention_until) は規程確定までの予約列とする。
"""

import sqlalchemy as sa
from alembic import op

revision = "0069_nsips_import_files"
down_revision = "0068_remaining_medications_and_footer"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """NSIPS 取込台帳テーブルと一意制約・CHECK 制約・検索インデックスを作成する。"""
    op.create_table(
        "nsips_import_files",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("file_id", sa.Text(), nullable=False),
        sa.Column("operation", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("received_at", sa.Text(), nullable=False),
        sa.Column("received_at_utc", sa.Text(), nullable=False),
        sa.Column("raw_payload", sa.Text(), nullable=False),
        sa.Column("target_event_id", sa.Text(), sa.ForeignKey("care_events.id")),
        sa.Column("target_event_ids", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("processed_at", sa.Text()),
        sa.Column("failure_reason", sa.Text()),
        sa.Column("retention_until", sa.Text()),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.UniqueConstraint(
            "tenant_id",
            "store_id",
            "file_id",
            "operation",
            name="uq_nsips_import_files_idempotency",
        ),
        sa.CheckConstraint(
            "operation IN ('register', 'update', 'delete', 'bulk')",
            name="ck_nsips_import_files_operation",
        ),
        sa.CheckConstraint(
            "status IN ('received', 'applied', 'failed')",
            name="ck_nsips_import_files_status",
        ),
    )
    op.create_index(
        "idx_nsips_import_files_file",
        "nsips_import_files",
        ["tenant_id", "store_id", "file_id", "received_at_utc"],
    )


def downgrade() -> None:
    """NSIPS 取込台帳テーブルを削除する（既存 care_events は変更しない）。"""
    op.drop_index("idx_nsips_import_files_file", table_name="nsips_import_files")
    op.drop_table("nsips_import_files")
