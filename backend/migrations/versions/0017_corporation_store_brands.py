"""法人ごとの屋号と店舗の屋号適用への参照を追加する。"""

from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0017_corporation_store_brands"
down_revision = "0016_insurance_designations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """既存の屋号を適用開始当時の開設者の屋号一覧へ移す。"""
    brands = op.create_table(
        "corporation_store_brands",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("corporation_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.UniqueConstraint("corporation_id", "name", name="uq_corporation_store_brand_name"),
    )
    links = op.create_table(
        "store_brand_catalog_links",
        sa.Column(
            "assignment_id",
            sa.Text(),
            sa.ForeignKey("store_brand_assignments.id"),
            primary_key=True,
        ),
        sa.Column(
            "catalog_brand_id",
            sa.Text(),
            sa.ForeignKey("corporation_store_brands.id"),
            nullable=False,
        ),
    )
    bind = op.get_bind()
    existing = (
        bind.execute(
            sa.text(
                """
            SELECT a.id, a.brand_name, COALESCE((
                SELECT e.corporation_id FROM store_events e
                WHERE e.store_id = a.store_id AND e.effective_date <= a.valid_from
                  AND e.kind IN ('registration', 'corporation_change')
                ORDER BY e.effective_date DESC, e.sequence DESC
                LIMIT 1
            ), s.corporation_id) AS corporation_id
            FROM store_brand_assignments a JOIN stores s ON s.id = a.store_id
            """
            )
        )
        .mappings()
        .all()
    )
    catalog: dict[tuple[str, str], str] = {}
    for row in existing:
        key = (str(row["corporation_id"]), str(row["brand_name"]))
        if key not in catalog:
            catalog[key] = str(uuid4())
            bind.execute(
                brands.insert().values(id=catalog[key], corporation_id=key[0], name=key[1])
            )
        bind.execute(links.insert().values(assignment_id=row["id"], catalog_brand_id=catalog[key]))


def downgrade() -> None:
    """店舗の屋号履歴を保持したまま法人別の屋号一覧を削除する。"""
    op.drop_table("store_brand_catalog_links")
    op.drop_table("corporation_store_brands")
