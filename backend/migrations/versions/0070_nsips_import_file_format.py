"""NSIPS 取込台帳へ形式・患者の保持列を追加する（#975）。

再処理で保存生データを正しく解釈するため、受信時の形式（json/csv）と
JSON 取込時の患者IDを初回受信から保持する。既存行は NULL（未保持）とし、
再処理時はファイル名の拡張子から形式を補う。
"""

import sqlalchemy as sa
from alembic import op

revision = "0070_nsips_import_file_format"
down_revision = "0069_nsips_import_files"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """台帳へ payload_format・patient_id 列と形式CHECK制約を追加する。"""
    with op.batch_alter_table("nsips_import_files") as batch_op:
        batch_op.add_column(sa.Column("payload_format", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("patient_id", sa.Text(), nullable=True))
        batch_op.create_check_constraint(
            "ck_nsips_import_files_payload_format",
            "payload_format IS NULL OR payload_format IN ('json', 'csv')",
        )


def downgrade() -> None:
    """payload_format・patient_id 列を削除する。"""
    with op.batch_alter_table("nsips_import_files") as batch_op:
        batch_op.drop_constraint("ck_nsips_import_files_payload_format", type_="check")
        batch_op.drop_column("patient_id")
        batch_op.drop_column("payload_format")
