"""NSIPS 取込台帳へ失敗スナップショットと受付別結果の保持列を追加する（#975）。

失敗コード・失敗種別・安全な行別詳細を保持し、失敗済みキーの再送を
再処理なし・時刻非依存で同じ失敗へ返す。適用時の受付番号とイベントの
対応を保持し、部分更新・順序変更の再送でも対応を崩さない。
既存行は NULL（未保持）とし、未保持の再送は従来の組み立てに委ねる。
"""

import sqlalchemy as sa
from alembic import op

revision = "0071_nsips_import_failure_snapshot"
down_revision = "0070_nsips_import_file_format"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """台帳へ failure_code・failure_details・result_receipts 列を追加する。"""
    with op.batch_alter_table("nsips_import_files") as batch_op:
        batch_op.add_column(sa.Column("failure_code", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("failure_details", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("result_receipts", sa.JSON(), nullable=True))


def downgrade() -> None:
    """failure_code・failure_details・result_receipts 列を削除する。"""
    with op.batch_alter_table("nsips_import_files") as batch_op:
        batch_op.drop_column("result_receipts")
        batch_op.drop_column("failure_details")
        batch_op.drop_column("failure_code")
