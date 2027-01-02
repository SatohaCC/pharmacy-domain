"""care_patient_external_ids の insurance を法人スコープ一意にする（#1077）。

仕様どおり (insurance_symbol, insurance_number) の突合・一意性を法人単位へ統一する。
rececon は店舗スコープのまま既存の uq_care_patient_external_ids で維持する。
"""

import sqlalchemy as sa
from alembic import op

revision = "0073_nsips_insurance_tenant_scope"
down_revision = "0072_nsips_spec_alignment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """既存重複がないことを検査したうえで insurance 用の部分一意インデックスを作成する。"""
    bind = op.get_bind()
    duplicate = bind.execute(
        sa.text(
            "SELECT tenant_id, ref_a, ref_b "
            "FROM care_patient_external_ids "
            "WHERE kind = 'insurance' "
            "GROUP BY tenant_id, ref_a, ref_b "
            "HAVING COUNT(*) > 1 "
            "LIMIT 1"
        )
    ).first()
    if duplicate is not None:
        raise RuntimeError(
            "upgrade不可: 同一法人内に重複する insurance 外部IDが存在するため "
            "uq_care_patient_external_ids_insurance を作成できません。"
        )

    op.create_index(
        "uq_care_patient_external_ids_insurance",
        "care_patient_external_ids",
        ["tenant_id", "kind", "ref_a", "ref_b"],
        unique=True,
        sqlite_where=sa.text("kind = 'insurance'"),
        postgresql_where=sa.text("kind = 'insurance'"),
    )


def downgrade() -> None:
    """insurance 用の部分一意インデックスを削除する。"""
    op.drop_index(
        "uq_care_patient_external_ids_insurance",
        table_name="care_patient_external_ids",
    )
