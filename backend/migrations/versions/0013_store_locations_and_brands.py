"""store_locations, store_location_revisions, store_brand_assignments, revisions を作成する。"""

import sqlalchemy as sa
from alembic import op

revision = "0013_store_locations_and_brands"
down_revision = "0012_store_corporation_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """店舗の物理拠点テーブルと屋号割当テーブル（現在投影・改訂履歴）を作成する。"""
    op.create_table(
        "store_locations",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("section", sa.Text(), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("has_privacy_counter", sa.Boolean(), nullable=False),
        sa.Column("is_smoke_free_premises", sa.Boolean(), nullable=False),
        sa.Column("is_independent_from_medical_institution", sa.Boolean(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
        sa.CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL)"
        ),
        sa.CheckConstraint("latitude IS NULL OR (latitude >= -90.0 AND latitude <= 90.0)"),
        sa.CheckConstraint("longitude IS NULL OR (longitude >= -180.0 AND longitude <= 180.0)"),
    )
    op.create_index("idx_store_locations_store_id", "store_locations", ["store_id"])

    op.create_table(
        "store_location_revisions",
        sa.Column(
            "location_id",
            sa.Text(),
            sa.ForeignKey("store_locations.id"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("section", sa.Text(), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("has_privacy_counter", sa.Boolean(), nullable=False),
        sa.Column("is_smoke_free_premises", sa.Boolean(), nullable=False),
        sa.Column("is_independent_from_medical_institution", sa.Boolean(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
        sa.CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL)"
        ),
        sa.CheckConstraint("latitude IS NULL OR (latitude >= -90.0 AND latitude <= 90.0)"),
        sa.CheckConstraint("longitude IS NULL OR (longitude >= -180.0 AND longitude <= 180.0)"),
    )
    op.create_index(
        "idx_store_location_revisions_loc_rec",
        "store_location_revisions",
        ["location_id", "recorded_at"],
    )

    op.create_table(
        "store_brand_assignments",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("brand_name", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("recorded_at", sa.Text(), nullable=False),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    )
    op.create_index("idx_store_brand_assignments_store_id", "store_brand_assignments", ["store_id"])

    op.create_table(
        "store_brand_assignment_revisions",
        sa.Column(
            "assignment_id",
            sa.Text(),
            sa.ForeignKey("store_brand_assignments.id"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("recorded_at", sa.Text(), primary_key=True, nullable=False),
        sa.Column("brand_name", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), nullable=True),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    )
    op.create_index(
        "idx_store_brand_revisions_assign_rec",
        "store_brand_assignment_revisions",
        ["assignment_id", "recorded_at"],
    )


def downgrade() -> None:
    """物理拠点・屋号割当テーブルを削除する。"""
    op.drop_index(
        "idx_store_brand_revisions_assign_rec", table_name="store_brand_assignment_revisions"
    )
    op.drop_table("store_brand_assignment_revisions")
    op.drop_index("idx_store_brand_assignments_store_id", table_name="store_brand_assignments")
    op.drop_table("store_brand_assignments")
    op.drop_index("idx_store_location_revisions_loc_rec", table_name="store_location_revisions")
    op.drop_table("store_location_revisions")
    op.drop_index("idx_store_locations_store_id", table_name="store_locations")
    op.drop_table("store_locations")
