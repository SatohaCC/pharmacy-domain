"""stores, store_events, store_operator_assignments, revisions テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0011_create_stores"
down_revision = "0010_corp_representative_name"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """店舗コア・変更イベント・開設者関係および改訂テーブルを作成する。"""
    op.create_table(
        "stores",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("business_status", sa.Text(), nullable=False),
        sa.Column("system_input_status", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "business_status IN "
            "('preparing', 'preparation_cancelled', 'open', 'suspended', 'closed')"
        ),
        sa.CheckConstraint("system_input_status IN ('enabled', 'read_only')"),
    )
    op.create_index("idx_stores_created_at", "stores", [sa.text("created_at DESC")])

    op.create_table(
        "store_events",
        sa.Column("sequence", sa.Integer(), primary_key=True),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("business_status", sa.Text(), nullable=True),
        sa.Column("system_input_status", sa.Text(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "business_status IS NULL OR business_status IN "
            "('preparing', 'preparation_cancelled', 'open', 'suspended', 'closed')"
        ),
        sa.CheckConstraint(
            "system_input_status IS NULL OR system_input_status IN ('enabled', 'read_only')"
        ),
        sa.CheckConstraint(
            "kind IN ('registration', 'name_change', 'status_change', 'system_input_status_change')"
        ),
        sa.CheckConstraint(
            "(kind = 'registration' AND name IS NOT NULL AND business_status IS NOT NULL "
            "AND system_input_status IS NOT NULL) "
            "OR (kind = 'name_change' AND name IS NOT NULL) "
            "OR (kind = 'status_change' AND business_status IS NOT NULL) "
            "OR (kind = 'system_input_status_change' AND system_input_status IS NOT NULL)"
        ),
    )
    op.create_index("idx_store_events_store_seq", "store_events", ["store_id", "sequence"])

    op.create_table(
        "store_operator_assignments",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column(
            "operator_corporation_id",
            sa.Text(),
            sa.ForeignKey("corporations.id"),
            nullable=False,
        ),
    )
    op.create_index(
        "idx_store_operator_assignments_store",
        "store_operator_assignments",
        ["store_id"],
    )
    op.create_index(
        "idx_store_operator_assignments_corp",
        "store_operator_assignments",
        ["operator_corporation_id"],
    )

    op.create_table(
        "store_operator_assignment_revisions",
        sa.Column(
            "assignment_id",
            sa.Text(),
            sa.ForeignKey("store_operator_assignments.id"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    )
    op.create_index(
        "idx_store_operator_revisions_period",
        "store_operator_assignment_revisions",
        ["assignment_id", "valid_from"],
    )


def downgrade() -> None:
    """店舗関連テーブルを削除する。"""
    op.drop_index(
        "idx_store_operator_revisions_period",
        table_name="store_operator_assignment_revisions",
    )
    op.drop_table("store_operator_assignment_revisions")
    op.drop_index("idx_store_operator_assignments_corp", table_name="store_operator_assignments")
    op.drop_index("idx_store_operator_assignments_store", table_name="store_operator_assignments")
    op.drop_table("store_operator_assignments")
    op.drop_index("idx_store_events_store_seq", table_name="store_events")
    op.drop_table("store_events")
    op.drop_index("idx_stores_created_at", table_name="stores")
    op.drop_table("stores")
