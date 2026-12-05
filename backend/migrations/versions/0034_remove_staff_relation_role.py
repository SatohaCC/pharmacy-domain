"""店舗配属の「役割」項目（staff_relation_revisions.role）を削除する。"""

import sqlalchemy as sa
from alembic import op

revision = "0034_remove_staff_relation_role"
down_revision = "0033_perm_dates_and_templates"
branch_labels = None
depends_on = None

_NEW_TABLE_ARGS = (sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),)
_OLD_TABLE_ARGS = (
    sa.CheckConstraint("(store_id IS NULL) = (role IS NULL)"),
    sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
)


def upgrade() -> None:
    """staff_relation_revisions から role カラムと制約を削除する。"""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        inspector = sa.inspect(bind)
        for item in inspector.get_check_constraints("staff_relation_revisions"):
            name = item.get("name")
            sqltext = str(item.get("sqltext") or "")
            if name and "role" in sqltext:
                op.drop_constraint(name, "staff_relation_revisions", type_="check")
        op.drop_column("staff_relation_revisions", "role")
    else:
        op.drop_index("idx_staff_relation_staff", table_name="staff_relation_revisions")
        with op.batch_alter_table(
            "staff_relation_revisions", recreate="always", table_args=_NEW_TABLE_ARGS
        ) as batch_op:
            batch_op.drop_column("role")
        op.create_index(
            "idx_staff_relation_staff",
            "staff_relation_revisions",
            ["staff_id", "relation_id", "recorded_at"],
        )


def downgrade() -> None:
    """staff_relation_revisions に role カラムと制約を復元する。"""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.add_column("staff_relation_revisions", sa.Column("role", sa.Text(), nullable=True))
        op.execute(
            sa.text(
                "UPDATE staff_relation_revisions SET role = '未設定' WHERE store_id IS NOT NULL"
            )
        )
        op.create_check_constraint(
            "ck_staff_relation_revisions_store_role",
            "staff_relation_revisions",
            "(store_id IS NULL) = (role IS NULL)",
        )
    else:
        op.add_column("staff_relation_revisions", sa.Column("role", sa.Text(), nullable=True))
        op.execute(
            sa.text(
                "UPDATE staff_relation_revisions SET role = '未設定' WHERE store_id IS NOT NULL"
            )
        )
        op.drop_index("idx_staff_relation_staff", table_name="staff_relation_revisions")
        with op.batch_alter_table(
            "staff_relation_revisions", recreate="always", table_args=_OLD_TABLE_ARGS
        ):
            pass
        op.create_index(
            "idx_staff_relation_staff",
            "staff_relation_revisions",
            ["staff_id", "relation_id", "recorded_at"],
        )
