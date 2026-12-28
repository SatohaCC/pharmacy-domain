"""薬歴確定時の患者頭書きを保存する列を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0060_care_event_profile_snapshot"
down_revision = "0059_care_patient_status_filters"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """既存の薬歴はスナップショットなしのまま移行する。"""
    op.add_column(
        "care_events",
        sa.Column("clinical_profile_snapshot", sa.JSON(none_as_null=True), nullable=True),
    )


def downgrade() -> None:
    """患者頭書きのスナップショット列を削除する。"""
    op.drop_column("care_events", "clinical_profile_snapshot")
