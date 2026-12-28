"""患者頭書きにかかりつけ同意と特定管理指導の有効期間を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0059_care_patient_status_filters"
down_revision = "0058_care_medications_search"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """患者区分の判定に使う列を追加する。"""
    op.add_column(
        "care_patient_profiles",
        sa.Column("primary_pharmacist_consent_store_id", sa.Text(), nullable=True),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column("primary_pharmacist_consent_from", sa.Text(), nullable=True),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column("primary_pharmacist_consent_to", sa.Text(), nullable=True),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column(
            "specific_management_target", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column("specific_management_valid_from", sa.Text(), nullable=True),
    )
    op.add_column(
        "care_patient_profiles", sa.Column("specific_management_valid_to", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    """患者区分の判定に使う列を追加と逆順に削除する。"""
    op.drop_column("care_patient_profiles", "specific_management_valid_to")
    op.drop_column("care_patient_profiles", "specific_management_valid_from")
    op.drop_column("care_patient_profiles", "specific_management_target")
    op.drop_column("care_patient_profiles", "primary_pharmacist_consent_to")
    op.drop_column("care_patient_profiles", "primary_pharmacist_consent_from")
    op.drop_column("care_patient_profiles", "primary_pharmacist_consent_store_id")
