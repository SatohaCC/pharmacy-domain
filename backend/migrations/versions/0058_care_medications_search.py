"""患者頭書きの併用薬とイベントの処方・調剤薬列を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0058_care_medications_search"
down_revision = "0057_care_patient_identity_and_schedule"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """concomitant_medications と dispensed_medications の JSON 列を追加する。"""
    op.add_column(
        "care_patient_profiles",
        sa.Column(
            "concomitant_medications",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "care_events",
        sa.Column(
            "dispensed_medications",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )


def downgrade() -> None:
    """追加した併用薬・処方/調剤薬の JSON 列を削除する。"""
    op.drop_column("care_events", "dispensed_medications")
    op.drop_column("care_patient_profiles", "concomitant_medications")
