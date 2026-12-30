"""検査値追記テーブル（care_lab_results）の作成と既存フッター設定への検査値補完（#829）。

契約骨格フェーズでは care_lab_results テーブル定義を配置し、既存フッター設定（店舗・法人・個人）への
lab_result（表示ON）補完と downgrade 除去は Green 工程で本実装する。
"""

import sqlalchemy as sa
from alembic import op

revision = "0066_lab_results_and_footer"
down_revision = "0065_medication_usage_history_footer"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """検査値追記テーブルを作成する（既存フッター設定への lab_result 補完は Green 工程で実装）。"""
    op.create_table(
        "care_lab_results",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("series_id", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("supersedes_id", sa.Text(), nullable=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("patient_id", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("item_name", sa.Text(), nullable=False),
        sa.Column("item_name_normalized", sa.Text(), nullable=False),
        sa.Column("lab_item_name", sa.Text(), nullable=True),
        sa.Column("measured_value", sa.Text(), nullable=False),
        sa.Column("unit", sa.Text(), nullable=False),
        sa.Column("measured_on", sa.Date(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("correction_reason", sa.Text(), nullable=True),
        sa.Column("origin_created_at", sa.Text(), nullable=False),
        sa.Column("origin_created_at_utc", sa.Text(), nullable=False),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.Column("recorded_at_utc", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ("tenant_id", "patient_id"),
            ("care_patient_profiles.tenant_id", "care_patient_profiles.patient_id"),
            name="fk_care_lab_results_patient",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "series_id",
            "revision",
            name="uq_care_lab_results_series_revision",
        ),
        sa.CheckConstraint("revision >= 1", name="ck_care_lab_results_revision"),
        sa.CheckConstraint(
            "(revision = 1 AND supersedes_id IS NULL AND correction_reason IS NULL) "
            "OR (revision > 1 AND supersedes_id IS NOT NULL AND correction_reason IS NOT NULL)",
            name="ck_care_lab_results_revision_fields",
        ),
    )
    op.create_index(
        "idx_care_lab_results_patient_store",
        "care_lab_results",
        ["tenant_id", "patient_id", "store_id", "measured_on"],
    )
    op.create_index(
        "idx_care_lab_results_series",
        "care_lab_results",
        ["tenant_id", "patient_id", "series_id", "revision"],
    )


def downgrade() -> None:
    """検査値追記テーブルを削除する（補完した lab_result フッターの除去は Green 工程で実装）。"""
    op.drop_index("idx_care_lab_results_series", table_name="care_lab_results")
    op.drop_index("idx_care_lab_results_patient_store", table_name="care_lab_results")
    op.drop_table("care_lab_results")
