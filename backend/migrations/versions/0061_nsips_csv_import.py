"""NSIPSのCSV登録に使う公開参照キーと外部ID紐付けを追加する。"""

import secrets

import sqlalchemy as sa
from alembic import op
from sqlalchemy import table

revision = "0061_nsips_csv_import"
down_revision = "0060_care_event_profile_snapshot"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """公開参照キー列・内容ハッシュ列・外部ID表を追加し、既存薬歴に公開キーを採番する。"""
    op.add_column(
        "care_events",
        sa.Column("public_ref", sa.Text(), nullable=True),
    )
    op.add_column(
        "care_events",
        sa.Column("source_content_hash", sa.Text(), nullable=True),
    )
    op.create_table(
        "care_patient_external_ids",
        sa.Column("tenant_id", sa.Text(), sa.ForeignKey("corporations.id"), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("ref_a", sa.Text(), nullable=False),
        sa.Column("ref_b", sa.Text(), nullable=False),
        sa.Column("patient_id", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ("tenant_id", "patient_id"),
            ("care_patient_profiles.tenant_id", "care_patient_profiles.patient_id"),
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "store_id",
            "kind",
            "ref_a",
            "ref_b",
            name="uq_care_patient_external_ids",
        ),
        sa.CheckConstraint(
            "kind IN ('insurance', 'rececon')", name="ck_care_patient_external_ids_kind"
        ),
    )

    events = table(
        "care_events",
        sa.Column("id", sa.Text()),
        sa.Column("public_ref", sa.Text()),
    )
    connection = op.get_bind()
    existing = connection.execute(sa.select(events.c.id)).scalars().all()
    used: set[str] = set()
    for event_id in existing:
        while True:
            public_ref = "cev_" + secrets.token_hex(6)
            if public_ref not in used:
                used.add(public_ref)
                break
        connection.execute(
            events.update().where(events.c.id == event_id).values(public_ref=public_ref)
        )

    # NOTE: public_ref の NOT NULL 化は SQLite の ALTER 制限を避けるため行わない。
    # 新規登録はアプリ層で必ず採番し、既存行は上記 backfill で埋める。
    # 一意性は UNIQUE INDEX で保証する（CREATE/DROP INDEX は両方言で再構築不要）。
    op.create_index("uq_care_events_public_ref", "care_events", ["public_ref"], unique=True)


def downgrade() -> None:
    """公開参照キー・内容ハッシュ・外部ID表を削除する。"""
    op.drop_index("uq_care_events_public_ref", table_name="care_events")
    op.drop_column("care_events", "source_content_hash")
    op.drop_column("care_events", "public_ref")
    op.drop_table("care_patient_external_ids")
