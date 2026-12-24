"""saved_readings: what the AI read stays when a file is deleted, for the same file again.

Revision ID: 7a4d2c9b1e63
Revises: 5f1c9e2d7a40
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "7a4d2c9b1e63"
down_revision = "5f1c9e2d7a40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    now = sa.text("now()")
    op.create_table(
        "saved_readings",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("reading", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )


def downgrade() -> None:
    op.drop_table("saved_readings")
