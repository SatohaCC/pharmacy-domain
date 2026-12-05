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

    vendor_default_job_titles = sa.table(
        "vendor_default_job_titles",
        sa.column("id", sa.Text()),
        sa.column("name", sa.Text()),
        sa.column("system_key", sa.Text()),
        sa.column("default_operations", sa.JSON()),
        sa.column("created_at", sa.Text()),
        sa.column("updated_at", sa.Text()),
    )
    seed_now = "2026-01-01T00:00:00+00:00"
    op.bulk_insert(
        vendor_default_job_titles,
        [
            {
                "id": "default-job-title-clerk",
                "name": "事務",
                "system_key": "clerk",
                "default_operations": ["medication_history_read"],
                "created_at": seed_now,
                "updated_at": seed_now,
            },
            {
                "id": "default-job-title-pharmacist",
                "name": "薬剤師",
                "system_key": "pharmacist",
                "default_operations": [
                    "medication_history_read",
                    "medication_history_write",
                    "personal_settings_manage",
                    "medication_history_confirm",
                ],
                "created_at": seed_now,
                "updated_at": seed_now,
            },
            {
                "id": "default-job-title-dispensing-assistant",
                "name": "調剤アシスタント",
                "system_key": "dispensing_assistant",
                "default_operations": ["medication_history_read"],
                "created_at": seed_now,
                "updated_at": seed_now,
            },
            {
                "id": "default-job-title-dietitian",
                "name": "栄養士",
                "system_key": "dietitian",
                "default_operations": ["medication_history_read"],
                "created_at": seed_now,
                "updated_at": seed_now,
            },
        ],
    )


def downgrade() -> None:
    """vendor_default_job_titles テーブルを削除する。"""
    op.drop_table("vendor_default_job_titles")
