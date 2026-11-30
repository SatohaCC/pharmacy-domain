"""スタッフ資格の改訂履歴を追加する。"""

import sqlalchemy as sa
from alembic import op

revision = "0020_staff_qualifications"
down_revision = "0019_staff_relations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """資格改訂テーブルを追加する。"""
    op.create_table(
        "staff_qualification_revisions",
        sa.Column("qualification_id", sa.Text(), primary_key=True),
        sa.Column("recorded_at", sa.Text(), primary_key=True),
        sa.Column("staff_id", sa.Text(), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("identifier", sa.Text(), nullable=False),
        sa.Column("experience_years", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Text(), nullable=False),
        sa.Column("valid_to", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.Text(), sa.ForeignKey("auth_users.id"), nullable=False),
        sa.CheckConstraint("valid_to IS NULL OR valid_from < valid_to"),
    )
    op.create_index(
        "idx_staff_qualification_revisions",
        "staff_qualification_revisions",
        ["staff_id", "qualification_id", "recorded_at"],
    )


def downgrade() -> None:
    """保存済みの資格履歴を失うダウングレードを拒否する。"""
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.execute(
            sa.text("LOCK TABLE staff_qualification_revisions IN ACCESS EXCLUSIVE MODE")
        )
    elif connection.dialect.name == "sqlite":
        connection.execute(sa.text("UPDATE staff_qualification_revisions SET kind = kind WHERE 0"))
    if connection.execute(sa.text("SELECT 1 FROM staff_qualification_revisions LIMIT 1")).first():
        raise RuntimeError("資格履歴があるため、ダウングレードはできません。")
    op.drop_table("staff_qualification_revisions")
