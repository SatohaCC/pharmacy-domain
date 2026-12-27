"""患者識別情報（氏名・生年月日・性別・継続的留意点）とイベント予定時刻を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0057_care_patient_identity_and_schedule"
down_revision = "0056_care_event_receipt"
branch_labels = None
depends_on = None

_SEX_CHECK_NAME = "ck_care_patient_profiles_sex"
_SEX_CHECK_SQL = "sex IN ('male', 'female', 'unknown')"
_IDX_OCCURRED = "idx_care_events_store_occurred"
_IDX_SCHEDULED = "idx_care_events_store_scheduled"


def upgrade() -> None:
    """患者識別6列・性別CHECK制約と scheduled_at・索引を追加する。"""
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
    op.create_index(_IDX_OCCURRED, "care_events", ["tenant_id", "store_id", "occurred_at"])
    op.create_index(_IDX_SCHEDULED, "care_events", ["tenant_id", "store_id", "scheduled_at"])


def downgrade() -> None:
    """scheduled_at・索引と care_patient_profiles の追加6列・CHECK制約を削除する。"""
    op.drop_index(_IDX_SCHEDULED, table_name="care_events")
    op.drop_index(_IDX_OCCURRED, table_name="care_events")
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
