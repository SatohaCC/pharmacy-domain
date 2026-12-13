"""データ承継の追記テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0047_data_successions"
down_revision = "0046_facility_standard_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "data_successions",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column(
            "source_corporation_id",
            sa.Text(),
            sa.ForeignKey("corporations.id"),
            nullable=False,
        ),
        sa.Column(
            "target_corporation_id",
            sa.Text(),
            sa.ForeignKey("corporations.id"),
            nullable=False,
        ),
        sa.Column("migration_date", sa.Date(), nullable=False),
        sa.Column("store_id_continuity", sa.Text(), nullable=False),
        sa.Column("consent_policy", sa.Text(), nullable=False),
        sa.Column("record_types", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("approved_by", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.Text(), nullable=True),
        sa.Column("executed_at", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint("source_corporation_id <> target_corporation_id"),
        sa.CheckConstraint("kind IN ('business_transfer', 'absorption_merger', 'incorporation')"),
        sa.CheckConstraint("store_id_continuity IN ('continue_existing', 'issue_new')"),
        sa.CheckConstraint("consent_policy IN ('patient_consent', 'joint_use')"),
        sa.CheckConstraint("status IN ('draft', 'approved', 'executed')"),
        sa.CheckConstraint(
            "(status = 'draft' AND approved_by IS NULL AND approved_at IS NULL "
            "AND executed_at IS NULL) OR "
            "(status = 'approved' AND approved_by IS NOT NULL AND approved_at IS NOT NULL "
            "AND executed_at IS NULL) OR "
            "(status = 'executed' AND approved_by IS NOT NULL AND approved_at IS NOT NULL "
            "AND executed_at IS NOT NULL AND idempotency_key IS NOT NULL)"
        ),
    )
    op.create_table(
        "succession_store_scopes",
        sa.Column("succession_id", sa.Text(), sa.ForeignKey("data_successions.id"), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.PrimaryKeyConstraint("succession_id", "store_id"),
    )
    op.create_table(
        "succession_idempotency",
        sa.Column("idempotency_key", sa.Text(), primary_key=True, nullable=False),
        sa.Column("succession_id", sa.Text(), sa.ForeignKey("data_successions.id"), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_table(
        "succession_store_copies",
        sa.Column("succession_id", sa.Text(), sa.ForeignKey("data_successions.id"), nullable=False),
        sa.Column("source_store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("target_store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("succession_id", "source_store_id"),
    )
    op.create_index(
        "idx_data_successions_source",
        "data_successions",
        ["source_corporation_id", "id"],
    )
    op.create_index(
        "idx_data_successions_target",
        "data_successions",
        ["target_corporation_id", "id"],
    )
    op.create_index(
        "idx_data_successions_status",
        "data_successions",
        ["status", "id"],
    )
    op.create_index(
        "idx_succession_scopes_store",
        "succession_store_scopes",
        ["store_id", "succession_id"],
    )
    op.create_index(
        "idx_succession_copies_target",
        "succession_store_copies",
        ["succession_id", "target_store_id"],
        unique=True,
    )
    op.create_table(
        "data_succession_revisions",
        sa.Column("succession_id", sa.Text(), sa.ForeignKey("data_successions.id"), nullable=False),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("approved_by", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.Text(), nullable=True),
        sa.Column("executed_at", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("succession_id", "recorded_at"),
        sa.CheckConstraint("status IN ('draft', 'approved', 'executed')"),
    )
    op.create_index(
        "idx_data_succession_revisions_lookup",
        "data_succession_revisions",
        ["succession_id", "recorded_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_data_succession_revisions_lookup", table_name="data_succession_revisions")
    op.drop_table("data_succession_revisions")
    op.drop_index("idx_succession_copies_target", table_name="succession_store_copies")
    op.drop_index("idx_succession_scopes_store", table_name="succession_store_scopes")
    op.drop_index("idx_data_successions_status", table_name="data_successions")
    op.drop_index("idx_data_successions_target", table_name="data_successions")
    op.drop_index("idx_data_successions_source", table_name="data_successions")
    op.drop_table("succession_store_copies")
    op.drop_table("succession_idempotency")
    op.drop_table("succession_store_scopes")
    op.drop_table("data_successions")
