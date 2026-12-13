"""Persist the last accessible store visited by each tenant account."""

import sqlalchemy as sa
from alembic import op

revision = "0039_tenant_last_store_visits"
down_revision = "0038_staff_relation_cancellation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tenant_last_store_visits",
        sa.Column("tenant_id", sa.Text(), primary_key=True),
        sa.Column("user_id", sa.Text(), primary_key=True),
        sa.Column(
            "store_id",
            sa.Text(),
            sa.ForeignKey("stores.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "tenant_id"],
            ["auth_users.id", "auth_users.tenant_id"],
            name="fk_tenant_last_store_visit_user",
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table("tenant_last_store_visits")
