"""スタッフの所属契約・店舗配属の改訂履歴を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0019_staff_relations"
down_revision = "0018_staff"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """所属・配属の履歴テーブルを追加する。"""
    op.create_table(
        "staff_relation_revisions",
        sa.Column("relation_id", sa.Text(), primary_key=True),
        sa.Column("recorded_at", sa.Text(), primary_key=True),
        sa.Column("staff_id", sa.Text(), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Text(), nullable=False),
        sa.Column("valid_to", sa.Text(), nullable=True),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("role", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.CheckConstraint("(store_id IS NULL) = (role IS NULL)"),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    )
    op.create_index(
        "idx_staff_relation_staff",
        "staff_relation_revisions",
        ["staff_id", "relation_id", "recorded_at"],
    )


def downgrade() -> None:
    """所属・配属の履歴テーブルを削除する。"""
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.execute(sa.text("LOCK TABLE staff_relation_revisions IN ACCESS EXCLUSIVE MODE"))
    elif connection.dialect.name == "sqlite":
        # 空の確認と削除の間に改訂が追記されないよう書き込みロックを取る。
        connection.execute(
            sa.text("UPDATE staff_relation_revisions SET category = category WHERE 0")
        )
    if connection.execute(sa.text("SELECT 1 FROM staff_relation_revisions LIMIT 1")).first():
        raise RuntimeError("所属・配属の履歴があるため、ダウングレードはできません。")
    op.drop_table("staff_relation_revisions")
