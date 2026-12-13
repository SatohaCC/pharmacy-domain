"""保守代行セッション（AssumeRole）テーブルを作成する（0040 系 2 head のマージ）。"""

import sqlalchemy as sa
from alembic import op

revision = "0041_delegated_support_sessions"
down_revision = ("0040_comprehensive_audit_logs", "0040_terminal_certificates")
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "delegated_support_sessions",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column(
            "tenant_id",
            sa.Text(),
            sa.ForeignKey("corporations.id"),
            nullable=False,
        ),
        sa.Column(
            "vendor_user_id",
            sa.Text(),
            sa.ForeignKey("auth_users.id"),
            nullable=False,
        ),
        sa.Column(
            "requested_by",
            sa.Text(),
            sa.ForeignKey("auth_users.id"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("allowed_operations", sa.JSON(), nullable=False),
        sa.Column("store_id", sa.Text(), sa.ForeignKey("stores.id"), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("valid_from", sa.Text(), nullable=False),
        sa.Column("valid_to", sa.Text(), nullable=False),
        sa.Column("requested_at", sa.Text(), nullable=False),
        sa.Column(
            "approved_by",
            sa.Text(),
            sa.ForeignKey("auth_users.id"),
            nullable=True,
        ),
        sa.Column("approved_at", sa.Text(), nullable=True),
        sa.Column("started_at", sa.Text(), nullable=True),
        sa.Column("ended_at", sa.Text(), nullable=True),
        sa.Column(
            "ended_by",
            sa.Text(),
            sa.ForeignKey("auth_users.id"),
            nullable=True,
        ),
        sa.Column("revoked_at", sa.Text(), nullable=True),
        sa.Column(
            "revoked_by",
            sa.Text(),
            sa.ForeignKey("auth_users.id"),
            nullable=True,
        ),
        sa.CheckConstraint("status IN ('requested', 'approved', 'active', 'ended', 'revoked')"),
        sa.CheckConstraint("valid_from < valid_to"),
        sa.CheckConstraint(
            "(status = 'approved' AND approved_by IS NOT NULL AND approved_at IS NOT NULL)"
            " OR (status != 'approved')"
        ),
        sa.CheckConstraint("(status != 'active' OR started_at IS NOT NULL)"),
    )
    op.create_index(
        "idx_delegated_support_sessions_tenant",
        "delegated_support_sessions",
        ["tenant_id", sa.text("requested_at DESC"), "id"],
    )
    op.create_index(
        "idx_delegated_support_sessions_vendor",
        "delegated_support_sessions",
        ["vendor_user_id", "status"],
    )
    op.create_index(
        "uq_delegated_support_sessions_vendor_open",
        "delegated_support_sessions",
        ["vendor_user_id"],
        unique=True,
        sqlite_where=sa.text("status IN ('requested', 'approved', 'active')"),
        postgresql_where=sa.text("status IN ('requested', 'approved', 'active')"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_delegated_support_sessions_vendor_open",
        table_name="delegated_support_sessions",
    )
    op.drop_index("idx_delegated_support_sessions_vendor", table_name="delegated_support_sessions")
    op.drop_index("idx_delegated_support_sessions_tenant", table_name="delegated_support_sessions")
    op.drop_table("delegated_support_sessions")
