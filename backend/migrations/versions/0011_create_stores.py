"""stores, store_history, store_operator_assignments, revisions テーブルを作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0011_create_stores"
down_revision = "0010_corp_representative_name"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """店舗コア・履歴・開設者関係および改訂テーブルを作成する。"""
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
        "store_history",
        sa.Column("sequence", sa.Integer(), primary_key=True),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("business_status", sa.Text(), nullable=False),
        sa.Column("system_input_status", sa.Text(), nullable=False),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
        sa.CheckConstraint(
            "business_status IN "
            "('preparing', 'preparation_cancelled', 'open', 'suspended', 'closed')"
        ),
        sa.CheckConstraint("system_input_status IN ('enabled', 'read_only')"),
        sa.CheckConstraint(
            "kind IN ('registration', 'name_change', 'status_change', 'system_input_status_change')"
        ),
    )
    op.create_index("idx_store_history_records", "store_history", ["store_id", "sequence"])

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
    op.drop_index("idx_store_history_records", table_name="store_history")
    op.drop_table("store_history")
    op.drop_index("idx_stores_created_at", table_name="stores")
    op.drop_table("stores")
