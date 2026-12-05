"""ベンダー管理のデフォルト職種・既定権限テーブルを追加する。"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0035_vendor_default_job_titles"
down_revision = "0034_remove_staff_relation_role"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """vendor_default_job_titles テーブルを作成する。"""
    op.create_table(
        "vendor_default_job_titles",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("system_key", sa.Text(), nullable=True),
        sa.Column("default_operations", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "system_key IS NULL OR system_key IN "
            "('pharmacist', 'clerk', 'dietitian', 'dispensing_assistant')"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_vendor_default_job_titles_name"),
    )


def downgrade() -> None:
    """vendor_default_job_titles テーブルを削除する。"""
    op.drop_table("vendor_default_job_titles")
