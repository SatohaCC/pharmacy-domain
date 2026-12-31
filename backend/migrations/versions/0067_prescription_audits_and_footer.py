"""処方監査・疑義照会テーブル作成と既存フッター設定への処方監査補完（#830 契約骨格）。

既存フッター設定（店舗・法人・個人）への prescription_audit（表示ON）補完と
downgrade 時の除去は Green 工程で本実装する。
"""

import sqlalchemy as sa
from alembic import op

revision = "0067_prescription_audits_and_footer"
down_revision = "0066_lab_results_and_footer"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """処方監査・疑義照会テーブルを作成する（既存フッター補完は Green 工程で実装）。"""
    op.create_table(
        "care_prescription_audits",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("patient_id", sa.Text(), nullable=False),
        sa.Column("event_id", sa.Text(), sa.ForeignKey("care_events.id"), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("audited_at", sa.Text(), nullable=False),
        sa.Column("audited_at_utc", sa.Text(), nullable=False),
        sa.Column("interaction_status", sa.Text(), nullable=False),
        sa.Column("duplication_status", sa.Text(), nullable=False),
        sa.Column("contraindication_status", sa.Text(), nullable=False),
        sa.Column("confirmation_summary", sa.Text(), nullable=False),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.Column("recorded_at_utc", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ("tenant_id", "patient_id"),
            ("care_patient_profiles.tenant_id", "care_patient_profiles.patient_id"),
            name="fk_care_prescription_audits_patient",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "event_id",
            name="uq_care_prescription_audits_event",
        ),
        sa.CheckConstraint(
            "interaction_status IN ('no_issue', 'needs_caution', 'concern')",
            name="ck_care_prescription_audits_interaction_status",
        ),
        sa.CheckConstraint(
            "duplication_status IN ('no_issue', 'needs_caution', 'concern')",
            name="ck_care_prescription_audits_duplication_status",
        ),
        sa.CheckConstraint(
            "contraindication_status IN ('no_issue', 'needs_caution', 'concern')",
            name="ck_care_prescription_audits_contraindication_status",
        ),
    )
    op.create_index(
        "idx_care_prescription_audits_patient_store",
        "care_prescription_audits",
        ["tenant_id", "patient_id", "store_id", "audited_at_utc"],
    )
    op.create_index(
        "idx_care_prescription_audits_event",
        "care_prescription_audits",
        ["tenant_id", "event_id"],
    )
    op.create_table(
        "care_prescription_inquiries",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column(
            "audit_id",
            sa.Text(),
            sa.ForeignKey("care_prescription_audits.id"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("patient_id", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("inquired_at", sa.Text(), nullable=False),
        sa.Column("inquired_at_utc", sa.Text(), nullable=False),
        sa.Column("inquiry_content", sa.Text(), nullable=False),
        sa.Column("response_content", sa.Text(), nullable=True),
        sa.Column(
            "prescription_changed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.Column("recorded_at_utc", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ("tenant_id", "patient_id"),
            ("care_patient_profiles.tenant_id", "care_patient_profiles.patient_id"),
            name="fk_care_prescription_inquiries_patient",
        ),
    )
    op.create_index(
        "idx_care_prescription_inquiries_audit",
        "care_prescription_inquiries",
        ["tenant_id", "audit_id", "inquired_at_utc"],
    )


def downgrade() -> None:
    """処方監査・疑義照会テーブルを削除する（補完フッター除去は Green 工程で実装）。"""
    op.drop_index("idx_care_prescription_inquiries_audit", table_name="care_prescription_inquiries")
    op.drop_table("care_prescription_inquiries")
    op.drop_index("idx_care_prescription_audits_event", table_name="care_prescription_audits")
    op.drop_index(
        "idx_care_prescription_audits_patient_store",
        table_name="care_prescription_audits",
    )
    op.drop_table("care_prescription_audits")
