"""確定後追記・訂正履歴と NSIPS 差分確認・イベント関連・引継ぎテーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0049_medication_history_extensions"
down_revision = "0048_periodic_regulatory_reports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "medication_revision_records",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("patient_id", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("author_id", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("before_entries", sa.JSON(), nullable=False),
        sa.Column("entries", sa.JSON(), nullable=False),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.Column("base_event_version", sa.Integer(), nullable=False),
        sa.Column("confirmed_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=True),
        sa.Column("confirmed_at", sa.Text(), nullable=True),
        sa.CheckConstraint("kind IN ('addendum', 'correction')"),
        sa.CheckConstraint("base_event_version >= 1"),
        sa.CheckConstraint("(confirmed_at IS NULL) = (confirmed_by IS NULL)"),
    )
    op.create_index(
        "idx_medication_revision_event",
        "medication_revision_records",
        ["tenant_id", "event_id", "recorded_at"],
    )
    op.create_table(
        "nsips_difference_confirmations",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("receipt_version", sa.Integer(), nullable=False),
        sa.Column("confirmed_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("confirmed_at", sa.Text(), nullable=False),
        sa.Column("base_event_version", sa.Integer(), nullable=False),
        sa.CheckConstraint("receipt_version >= 1"),
        sa.CheckConstraint("base_event_version >= 1"),
    )
    op.create_index(
        "idx_nsips_confirmation_event",
        "nsips_difference_confirmations",
        ["tenant_id", "event_id", "receipt_version"],
    )
    op.create_table(
        "care_event_links",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("patient_id", sa.Text(), nullable=False),
        sa.Column("source_event_id", sa.Text(), nullable=False),
        sa.Column("target_event_id", sa.Text(), nullable=False),
        sa.Column("relation_type", sa.Text(), nullable=False),
        sa.Column("registered_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("registered_at", sa.Text(), nullable=False),
        sa.CheckConstraint("source_event_id <> target_event_id"),
        sa.CheckConstraint("relation_type IN ('related', 'follow_up_source')"),
    )
    op.create_index(
        "idx_care_event_links_source",
        "care_event_links",
        ["tenant_id", "source_event_id"],
    )
    op.create_index(
        "idx_care_event_links_target",
        "care_event_links",
        ["tenant_id", "target_event_id"],
    )
    op.create_table(
        "follow_up_handover_records",
        sa.Column("record_id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("patient_id", sa.Text(), nullable=False),
        sa.Column("source_event_id", sa.Text(), nullable=False),
        sa.Column("source_store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("receiving_store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("receiving_event_id", sa.Text(), nullable=False),
        sa.Column("implemented_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("implemented_at", sa.Text(), nullable=False),
        sa.CheckConstraint("source_store_id <> receiving_store_id"),
    )
    op.create_index(
        "idx_follow_up_handover_source",
        "follow_up_handover_records",
        ["tenant_id", "source_event_id"],
    )
    op.create_index(
        "idx_follow_up_handover_receiving",
        "follow_up_handover_records",
        ["tenant_id", "receiving_event_id"],
    )
    op.add_column("care_events", sa.Column("nsips_receipt_version", sa.Integer(), nullable=True))
    op.add_column(
        "care_events",
        sa.Column("reopen_pending", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "care_events",
        sa.Column("nsips_change_visible", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("care_events", "nsips_change_visible")
    op.drop_column("care_events", "reopen_pending")
    op.drop_column("care_events", "nsips_receipt_version")
    op.drop_index("idx_follow_up_handover_receiving", table_name="follow_up_handover_records")
    op.drop_index("idx_follow_up_handover_source", table_name="follow_up_handover_records")
    op.drop_table("follow_up_handover_records")
    op.drop_index("idx_care_event_links_target", table_name="care_event_links")
    op.drop_index("idx_care_event_links_source", table_name="care_event_links")
    op.drop_table("care_event_links")
    op.drop_index("idx_nsips_confirmation_event", table_name="nsips_difference_confirmations")
    op.drop_table("nsips_difference_confirmations")
    op.drop_index("idx_medication_revision_event", table_name="medication_revision_records")
    op.drop_table("medication_revision_records")
