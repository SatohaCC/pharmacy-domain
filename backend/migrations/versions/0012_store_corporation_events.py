"""店舗の所属法人履歴を stores.corporation_id と store_events へ統合する。"""

import sqlalchemy as sa
from alembic import op

revision = "0012_store_corporation_events"
down_revision = "0011_create_stores"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """stores.corporation_id と store_events(corporation_change) を追加する。"""
    bind = op.get_bind()
    op.add_column("stores", sa.Column("corporation_id", sa.Text(), nullable=True))

    # 既存店舗があれば最新の開設者法人 ID をバックフィルする。
    bind.execute(
        sa.text(
            "UPDATE stores SET corporation_id = ("
            "  SELECT a.operator_corporation_id "
            "  FROM store_operator_assignments a "
            "  JOIN store_operator_assignment_revisions r ON r.assignment_id = a.id "
            "  WHERE a.store_id = stores.id "
            "  ORDER BY r.valid_from DESC, r.recorded_at DESC "
            "  LIMIT 1"
            ")"
        )
    )

    if bind.dialect.name == "sqlite":
        stores_checks = (
            sa.CheckConstraint(
                "business_status IN "
                "('preparing', 'preparation_cancelled', 'open', 'suspended', 'closed')"
            ),
            sa.CheckConstraint("system_input_status IN ('enabled', 'read_only')"),
        )
        with op.batch_alter_table(
            "stores", recreate="always", table_args=stores_checks
        ) as batch_op:
            batch_op.alter_column("corporation_id", existing_type=sa.Text(), nullable=False)
            batch_op.create_foreign_key(
                "fk_stores_corporation_id",
                "corporations",
                ["corporation_id"],
                ["id"],
            )
    else:
        op.alter_column("stores", "corporation_id", existing_type=sa.Text(), nullable=False)
        op.create_foreign_key(
            "fk_stores_corporation_id",
            "stores",
            "corporations",
            ["corporation_id"],
            ["id"],
        )
    op.create_index("idx_stores_corporation_id", "stores", ["corporation_id"])

    op.create_table(
        "store_events_v2",
        sa.Column("sequence", sa.Integer(), primary_key=True),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("corporation_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=True),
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
            "kind IN ('registration', 'name_change', 'status_change', "
            "'system_input_status_change', 'corporation_change')"
        ),
        sa.CheckConstraint(
            "(kind = 'registration' AND name IS NOT NULL AND corporation_id IS NOT NULL "
            "AND business_status IS NOT NULL AND system_input_status IS NOT NULL) "
            "OR (kind = 'name_change' AND name IS NOT NULL) "
            "OR (kind = 'status_change' AND business_status IS NOT NULL) "
            "OR (kind = 'system_input_status_change' AND system_input_status IS NOT NULL) "
            "OR (kind = 'corporation_change' AND corporation_id IS NOT NULL)"
        ),
    )

    bind.execute(
        sa.text(
            "INSERT INTO store_events_v2 ("
            "  store_id, kind, effective_date, name, corporation_id, "
            "  business_status, system_input_status, evidence, recorded_at, recorded_by"
            ") "
            "SELECT "
            "  e.store_id, e.kind, e.effective_date, e.name, "
            "  CASE WHEN e.kind = 'registration' THEN ("
            "    SELECT a.operator_corporation_id "
            "    FROM store_operator_assignments a "
            "    JOIN store_operator_assignment_revisions r ON r.assignment_id = a.id "
            "    WHERE a.store_id = e.store_id "
            "    ORDER BY r.valid_from ASC, r.recorded_at ASC "
            "    LIMIT 1"
            "  ) ELSE NULL END, "
            "  e.business_status, e.system_input_status, e.evidence, e.recorded_at, e.recorded_by "
            "FROM store_events e "
            "ORDER BY e.sequence ASC"
        )
    )

    op.drop_index("idx_store_events_store_seq", table_name="store_events")
    op.drop_table("store_events")
    op.rename_table("store_events_v2", "store_events")
    op.create_index("idx_store_events_store_seq", "store_events", ["store_id", "sequence"])

    op.drop_index(
        "idx_store_operator_revisions_period",
        table_name="store_operator_assignment_revisions",
    )
    op.drop_table("store_operator_assignment_revisions")
    op.drop_index("idx_store_operator_assignments_corp", table_name="store_operator_assignments")
    op.drop_index("idx_store_operator_assignments_store", table_name="store_operator_assignments")
    op.drop_table("store_operator_assignments")


def downgrade() -> None:
    """0011_create_stores 相当のテーブル構成へ戻す。"""
    bind = op.get_bind()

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

    op.create_table(
        "store_events_v1",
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
    bind.execute(
        sa.text(
            "INSERT INTO store_events_v1 ("
            "  store_id, kind, effective_date, name, business_status, "
            "  system_input_status, evidence, recorded_at, recorded_by"
            ") "
            "SELECT "
            "  store_id, kind, effective_date, name, business_status, "
            "  system_input_status, evidence, recorded_at, recorded_by "
            "FROM store_events "
            "WHERE kind <> 'corporation_change' "
            "ORDER BY sequence ASC"
        )
    )
    op.drop_index("idx_store_events_store_seq", table_name="store_events")
    op.drop_table("store_events")
    op.rename_table("store_events_v1", "store_events")
    op.create_index("idx_store_events_store_seq", "store_events", ["store_id", "sequence"])

    op.drop_index("idx_stores_corporation_id", table_name="stores")
    if bind.dialect.name == "sqlite":
        stores_checks = (
            sa.CheckConstraint(
                "business_status IN "
                "('preparing', 'preparation_cancelled', 'open', 'suspended', 'closed')"
            ),
            sa.CheckConstraint("system_input_status IN ('enabled', 'read_only')"),
        )
        with op.batch_alter_table(
            "stores", recreate="always", table_args=stores_checks
        ) as batch_op:
            batch_op.drop_column("corporation_id")
    else:
        op.drop_constraint("fk_stores_corporation_id", "stores", type_="foreignkey")
        op.drop_column("stores", "corporation_id")
