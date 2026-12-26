"""受付イベントに取込元の受付番号を保持する。"""

import sqlalchemy as sa
from alembic import op

revision = "0056_care_event_receipt"
down_revision = "0055_group_assessment_evidence"
branch_labels = None
depends_on = None

_INDEX = "uq_care_events_source_receipt"


def upgrade() -> None:
    op.add_column("care_events", sa.Column("source_receipt_id", sa.Text(), nullable=True))
    op.create_index(
        _INDEX, "care_events", ["tenant_id", "store_id", "source_receipt_id"], unique=True
    )


def downgrade() -> None:
    op.drop_index(_INDEX, table_name="care_events")
    op.drop_column("care_events", "source_receipt_id")
