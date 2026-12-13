"""Create the terminal client certificate registry table."""

import sqlalchemy as sa
from alembic import op

revision = "0040_terminal_certificates"
down_revision = "0039_tenant_last_store_visits"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "terminal_certificates",
        sa.Column("id", sa.Text(), primary_key=True, nullable=False),
        sa.Column(
            "tenant_id",
            sa.Text(),
            sa.ForeignKey("corporations.id"),
            nullable=False,
        ),
        sa.Column("terminal_label", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("serial", sa.Text(), nullable=False),
        sa.Column("issuer", sa.Text(), nullable=True),
        sa.Column("subject", sa.Text(), nullable=True),
        sa.Column("valid_from", sa.Text(), nullable=False),
        sa.Column("valid_to", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("issued_at", sa.Text(), nullable=False),
        sa.Column(
            "issued_by",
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
        sa.Column("revocation_reason", sa.Text(), nullable=True),
        sa.Column("replaced_by_certificate_id", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.CheckConstraint("status IN ('active', 'revoked')"),
        sa.CheckConstraint("valid_from < valid_to"),
        sa.CheckConstraint(
            "(status = 'active' AND revoked_at IS NULL) OR "
            "(status = 'revoked' AND revoked_at IS NOT NULL)"
        ),
        sa.ForeignKeyConstraint(
            ["replaced_by_certificate_id"],
            ["terminal_certificates.id"],
            name="fk_terminal_certificates_replaced_by",
        ),
    )
    op.create_index(
        "idx_terminal_certificates_tenant_id",
        "terminal_certificates",
        ["tenant_id"],
    )
    op.create_index(
        "uq_terminal_certificates_fingerprint",
        "terminal_certificates",
        ["fingerprint"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_terminal_certificates_fingerprint", table_name="terminal_certificates")
    op.drop_index("idx_terminal_certificates_tenant_id", table_name="terminal_certificates")
    op.drop_table("terminal_certificates")
