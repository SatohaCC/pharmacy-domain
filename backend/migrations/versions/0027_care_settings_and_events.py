"""薬歴認可に必要な患者参照・イベント・設定の保存先を作る。"""

import sqlalchemy as sa
from alembic import op

revision = "0027_care_settings_and_events"
down_revision = "0026_store_closed_view_options"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "care_patient_profiles",
        sa.Column("tenant_id", sa.Text, sa.ForeignKey("corporations.id"), primary_key=True),
        sa.Column("patient_id", sa.Text, primary_key=True),
        sa.Column("allergies", sa.JSON, nullable=False),
        sa.Column("adverse_reactions", sa.JSON, nullable=False),
    )
    op.create_table(
        "care_settings_revisions",
        sa.Column("sequence", sa.Integer, primary_key=True),
        sa.Column("version", sa.Text, nullable=False, unique=True),
        sa.Column("tenant_id", sa.Text, sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("store_id", sa.Text, sa.ForeignKey("stores.id")),
        sa.Column("checklists", sa.JSON, nullable=False),
        sa.Column("nsips_change_policy", sa.Text),
        sa.Column("recorded_by", sa.Text, sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column("recorded_at", sa.Text, nullable=False),
        sa.CheckConstraint("nsips_change_policy IN ('reopen', 'keep_completed')"),
    )
    op.create_index(
        "idx_care_settings_scope", "care_settings_revisions", ["tenant_id", "store_id", "sequence"]
    )
    op.create_table(
        "care_custom_event_types",
        sa.Column("tenant_id", sa.Text, sa.ForeignKey("corporations.id"), primary_key=True),
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.UniqueConstraint("tenant_id", "name"),
    )
    op.create_table(
        "care_personal_settings",
        sa.Column("tenant_id", sa.Text, sa.ForeignKey("corporations.id"), primary_key=True),
        sa.Column("user_id", sa.Text, sa.ForeignKey("auth_users.id"), primary_key=True),
        sa.Column("history_order", sa.Text, nullable=False),
        sa.CheckConstraint("history_order IN ('newest_first', 'oldest_first')"),
    )
    op.create_table(
        "care_events",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("tenant_id", sa.Text, nullable=False),
        sa.Column("patient_id", sa.Text, nullable=False),
        sa.Column("store_id", sa.Text, sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("event_type_id", sa.Text, nullable=False),
        sa.Column("event_type_name", sa.Text, nullable=False),
        sa.Column("occurred_at", sa.Text, nullable=False),
        sa.Column("created_at", sa.Text, nullable=False),
        sa.Column("created_by", sa.Text, sa.ForeignKey("auth_users.id"), nullable=False),
        sa.Column(
            "corporation_settings_version",
            sa.Text,
            sa.ForeignKey("care_settings_revisions.version"),
        ),
        sa.Column(
            "store_settings_version", sa.Text, sa.ForeignKey("care_settings_revisions.version")
        ),
        sa.Column("checklist", sa.JSON, nullable=False),
        sa.Column("nsips_change_policy", sa.Text, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("draft_entries", sa.JSON(none_as_null=True)),
        sa.Column("author_id", sa.Text, sa.ForeignKey("auth_users.id")),
        sa.Column("confirmed_by", sa.Text, sa.ForeignKey("auth_users.id")),
        sa.Column("confirmed_at", sa.Text),
        sa.ForeignKeyConstraint(
            ("tenant_id", "patient_id"),
            ("care_patient_profiles.tenant_id", "care_patient_profiles.patient_id"),
        ),
        sa.CheckConstraint("nsips_change_policy IN ('reopen', 'keep_completed')"),
        sa.CheckConstraint("version >= 1"),
        sa.CheckConstraint("(draft_entries IS NULL) = (author_id IS NULL)"),
        sa.CheckConstraint("(confirmed_at IS NULL) = (confirmed_by IS NULL)"),
        sa.CheckConstraint("confirmed_at IS NULL OR draft_entries IS NOT NULL"),
    )
    op.create_index(
        "idx_care_events_patient", "care_events", ["tenant_id", "patient_id", "store_id"]
    )


def downgrade() -> None:
    op.drop_table("care_events")
    op.drop_table("care_personal_settings")
    op.drop_table("care_custom_event_types")
    op.drop_table("care_settings_revisions")
    op.drop_table("care_patient_profiles")
