"""Track tickets published by the Nexolith analytics flow.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "nexolith_processed_tickets",
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("ticket_id"),
    )
    op.create_index(
        "ix_nexolith_processed_tickets_processed_at",
        "nexolith_processed_tickets",
        ["processed_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_nexolith_processed_tickets_processed_at",
        table_name="nexolith_processed_tickets",
    )
    op.drop_table("nexolith_processed_tickets")
