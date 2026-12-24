"""The AI's notes of every page, and its comparison of a bid with the checklist.

Revision ID: 5a8e3d90b7c2
Revises: 2f6b9c81d4e7
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "5a8e3d90b7c2"
down_revision = "2f6b9c81d4e7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("page_notes", postgresql.JSONB(), nullable=True))
    op.add_column("bids", sa.Column("ai_check", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("bids", "ai_check")
    op.drop_column("documents", "page_notes")
