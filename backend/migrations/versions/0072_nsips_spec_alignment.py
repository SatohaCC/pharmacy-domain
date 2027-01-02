"""NSIPS 取込台帳の operation/status 刷新と is_bulk 列追加（#1069）。

operation を register/update/delete/bulk -> create/update/delete へ、
status を received/applied/failed -> pending/applied/failed へ統一する。
一括（B_）由来行は is_bulk=TRUE で識別し、一意制約を
(tenant_id, store_id, file_id, operation, is_bulk) へ拡張して
同一 file_id での A_/U_/B_ の共存と冪等性を維持する。
"""

import sqlalchemy as sa
from alembic import op

revision = "0072_nsips_spec_alignment"
down_revision = "0071_nsips_import_failure_snapshot"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """is_bulk 列を追加し、既存値変換・5列一意制約・新 CHECK 制約を適用する。"""
    with op.batch_alter_table("nsips_import_files") as batch_op:
        batch_op.add_column(
            sa.Column("is_bulk", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.drop_constraint("uq_nsips_import_files_idempotency", type_="unique")
        batch_op.drop_constraint("ck_nsips_import_files_operation", type_="check")
        batch_op.drop_constraint("ck_nsips_import_files_status", type_="check")

    op.execute(sa.text("UPDATE nsips_import_files SET is_bulk = TRUE WHERE operation = 'bulk'"))
    op.execute(
        sa.text(
            "UPDATE nsips_import_files "
            "SET operation = 'update' "
            "WHERE operation = 'bulk' "
            "AND EXISTS ("
            "  SELECT 1 FROM nsips_import_files AS reg "
            "  WHERE reg.tenant_id = nsips_import_files.tenant_id "
            "    AND reg.store_id = nsips_import_files.store_id "
            "    AND reg.file_id = nsips_import_files.file_id "
            "    AND reg.operation = 'register' "
            "    AND reg.status = 'applied'"
            ")"
        )
    )
    op.execute(
        sa.text(
            "UPDATE nsips_import_files "
            "SET operation = 'create' "
            "WHERE operation IN ('register', 'bulk')"
        )
    )
    op.execute(
        sa.text("UPDATE nsips_import_files SET status = 'pending' WHERE status = 'received'")
    )

    with op.batch_alter_table("nsips_import_files") as batch_op:
        batch_op.create_unique_constraint(
            "uq_nsips_import_files_idempotency",
            ["tenant_id", "store_id", "file_id", "operation", "is_bulk"],
        )
        batch_op.create_check_constraint(
            "ck_nsips_import_files_operation",
            "operation IN ('create', 'update', 'delete')",
        )
        batch_op.create_check_constraint(
            "ck_nsips_import_files_status",
            "status IN ('pending', 'applied', 'failed')",
        )


def downgrade() -> None:
    """5列一意制約・新 CHECK 制約を外し、旧値・4列一意制約へ戻して is_bulk 列を削除する。"""
    with op.batch_alter_table("nsips_import_files") as batch_op:
        batch_op.drop_constraint("uq_nsips_import_files_idempotency", type_="unique")
        batch_op.drop_constraint("ck_nsips_import_files_operation", type_="check")
        batch_op.drop_constraint("ck_nsips_import_files_status", type_="check")

    op.execute(
        sa.text(
            "UPDATE nsips_import_files "
            "SET operation = 'bulk' "
            "WHERE operation = 'create' AND is_bulk = TRUE"
        )
    )
    op.execute(
        sa.text(
            "UPDATE nsips_import_files "
            "SET operation = 'bulk' "
            "WHERE operation = 'update' AND is_bulk = TRUE "
            "AND NOT EXISTS ("
            "  SELECT 1 FROM nsips_import_files AS b "
            "  WHERE b.tenant_id = nsips_import_files.tenant_id "
            "    AND b.store_id = nsips_import_files.store_id "
            "    AND b.file_id = nsips_import_files.file_id "
            "    AND b.operation = 'bulk'"
            ")"
        )
    )
    op.execute(
        sa.text(
            "UPDATE nsips_import_files "
            "SET operation = 'register' "
            "WHERE operation = 'create' AND is_bulk = FALSE"
        )
    )
    op.execute(
        sa.text("UPDATE nsips_import_files SET status = 'received' WHERE status = 'pending'")
    )

    with op.batch_alter_table("nsips_import_files") as batch_op:
        batch_op.drop_column("is_bulk")
        batch_op.create_unique_constraint(
            "uq_nsips_import_files_idempotency",
            ["tenant_id", "store_id", "file_id", "operation"],
        )
        batch_op.create_check_constraint(
            "ck_nsips_import_files_operation",
            "operation IN ('register', 'update', 'delete', 'bulk')",
        )
        batch_op.create_check_constraint(
            "ck_nsips_import_files_status",
            "status IN ('received', 'applied', 'failed')",
        )
