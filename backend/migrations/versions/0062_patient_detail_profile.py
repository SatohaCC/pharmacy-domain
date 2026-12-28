"""患者詳細に使う公開参照キー・身体情報・住所電話・版番号を患者頭書きへ追加する。"""

import secrets

import sqlalchemy as sa
from alembic import op
from sqlalchemy import table

revision = "0062_patient_detail_profile"
down_revision = "0061_nsips_csv_import"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """患者頭書きへ6列を追加し、既存行へ公開参照キーを採番する。"""
    op.add_column(
        "care_patient_profiles",
        sa.Column("public_ref", sa.Text(), nullable=True),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column("height_cm", sa.Text(), nullable=True),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column("weight_kg", sa.Text(), nullable=True),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column("address", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column("phone", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "care_patient_profiles",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table(
            "care_patient_profiles",
            recreate="always",
            table_args=(
                sa.CheckConstraint("version >= 1", name="ck_care_patient_profiles_version"),
            ),
        ):
            pass
    else:
        op.create_check_constraint(
            "ck_care_patient_profiles_version",
            "care_patient_profiles",
            "version >= 1",
        )

    profiles = table(
        "care_patient_profiles",
        sa.Column("tenant_id", sa.Text()),
        sa.Column("patient_id", sa.Text()),
        sa.Column("public_ref", sa.Text()),
    )
    connection = op.get_bind()
    existing = connection.execute(sa.select(profiles.c.tenant_id, profiles.c.patient_id)).all()
    used: set[str] = set()
    for tenant_id, patient_id in existing:
        while True:
            public_ref = "pat_" + secrets.token_hex(6)
            if public_ref not in used:
                used.add(public_ref)
                break
        connection.execute(
            profiles.update()
            .where(
                profiles.c.tenant_id == tenant_id,
                profiles.c.patient_id == patient_id,
            )
            .values(public_ref=public_ref)
        )

    # NOTE: public_ref の NOT NULL 化は SQLite の ALTER 制限を避けるため行わない。
    # 新規登録はアプリ層で必ず採番し、既存行は上記 backfill で埋める。
    # 一意性は UNIQUE INDEX で保証する（CREATE/DROP INDEX は両方言で再構築不要）。
    op.create_index(
        "uq_care_patient_profiles_public_ref",
        "care_patient_profiles",
        ["public_ref"],
        unique=True,
    )


def downgrade() -> None:
    """患者詳細用の6列と制約・索引を削除する。"""
    op.drop_index("uq_care_patient_profiles_public_ref", table_name="care_patient_profiles")
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("care_patient_profiles", recreate="always") as batch_op:
            batch_op.drop_constraint("ck_care_patient_profiles_version", type_="check")
            batch_op.drop_column("version")
            batch_op.drop_column("phone")
            batch_op.drop_column("address")
            batch_op.drop_column("weight_kg")
            batch_op.drop_column("height_cm")
            batch_op.drop_column("public_ref")
    else:
        op.drop_constraint(
            "ck_care_patient_profiles_version", "care_patient_profiles", type_="check"
        )
        op.drop_column("care_patient_profiles", "version")
        op.drop_column("care_patient_profiles", "phone")
        op.drop_column("care_patient_profiles", "address")
        op.drop_column("care_patient_profiles", "weight_kg")
        op.drop_column("care_patient_profiles", "height_cm")
        op.drop_column("care_patient_profiles", "public_ref")
