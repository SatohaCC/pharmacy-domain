"""患者識別情報（氏名・生年月日・性別・継続的留意点）と予定・UTC検索列を追加する。"""

from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision = "0057_care_patient_identity_and_schedule"
down_revision = "0056_care_event_receipt"
branch_labels = None
depends_on = None

_SEX_CHECK_NAME = "ck_care_patient_profiles_sex"
_SEX_CHECK_SQL = "sex IN ('male', 'female', 'unknown')"
_IDX_REFERENCE_UTC = "idx_care_events_store_reference_utc"


def _canonical_utc(iso_text: str) -> str:
    """ISO 8601 日時文字列を比較可能な固定幅 UTC 形式へ正規化する。"""
    return datetime.fromisoformat(iso_text).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def upgrade() -> None:
    """患者識別6列・性別CHECK制約と scheduled_at・UTC検索列・索引を追加する。"""
    op.add_column(
        "care_patient_profiles",
        sa.Column("full_name", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column("full_name_kana", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column("birth_date", sa.Text(), nullable=True),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column("sex", sa.Text(), nullable=False, server_default="unknown"),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column(
            "has_ongoing_precaution",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column("updated_at", sa.Text(), nullable=True),
    )

    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table(
            "care_patient_profiles",
            recreate="always",
            table_args=(sa.CheckConstraint(_SEX_CHECK_SQL, name=_SEX_CHECK_NAME),),
        ):
            pass
    else:
        op.create_check_constraint(_SEX_CHECK_NAME, "care_patient_profiles", _SEX_CHECK_SQL)

    op.add_column("care_events", sa.Column("scheduled_at", sa.Text(), nullable=True))
    op.add_column(
        "care_events",
        sa.Column("is_scheduled_only", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "care_events",
        sa.Column("reference_at_utc", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "care_events",
        sa.Column("created_at_utc", sa.Text(), nullable=False, server_default=""),
    )

    care_events = sa.table(
        "care_events",
        sa.column("id", sa.Text()),
        sa.column("occurred_at", sa.Text()),
        sa.column("created_at", sa.Text()),
        sa.column("reference_at_utc", sa.Text()),
        sa.column("created_at_utc", sa.Text()),
    )
    rows = bind.execute(
        sa.select(care_events.c.id, care_events.c.occurred_at, care_events.c.created_at)
    ).all()
    for row in rows:
        bind.execute(
            care_events.update()
            .where(care_events.c.id == row.id)
            .values(
                reference_at_utc=_canonical_utc(str(row.occurred_at)),
                created_at_utc=_canonical_utc(str(row.created_at)),
            )
        )

    op.create_index(
        _IDX_REFERENCE_UTC,
        "care_events",
        ["tenant_id", "store_id", "reference_at_utc", "created_at_utc", "id"],
    )


def downgrade() -> None:
    """UTC検索索引・追加4列と care_patient_profiles の追加6列・CHECK制約を削除する。"""
    op.drop_index(_IDX_REFERENCE_UTC, table_name="care_events")
    op.drop_column("care_events", "created_at_utc")
    op.drop_column("care_events", "reference_at_utc")
    op.drop_column("care_events", "is_scheduled_only")
    op.drop_column("care_events", "scheduled_at")

    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("care_patient_profiles", recreate="always") as batch_op:
            batch_op.drop_constraint(_SEX_CHECK_NAME, type_="check")
            batch_op.drop_column("updated_at")
            batch_op.drop_column("has_ongoing_precaution")
            batch_op.drop_column("sex")
            batch_op.drop_column("birth_date")
            batch_op.drop_column("full_name_kana")
            batch_op.drop_column("full_name")
    else:
        op.execute(
            sa.text(
                f"ALTER TABLE care_patient_profiles DROP CONSTRAINT IF EXISTS {_SEX_CHECK_NAME}"
            )
        )
        op.drop_column("care_patient_profiles", "updated_at")
        op.drop_column("care_patient_profiles", "has_ongoing_precaution")
        op.drop_column("care_patient_profiles", "sex")
        op.drop_column("care_patient_profiles", "birth_date")
        op.drop_column("care_patient_profiles", "full_name_kana")
        op.drop_column("care_patient_profiles", "full_name")
