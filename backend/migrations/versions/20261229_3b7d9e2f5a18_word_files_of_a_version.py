"""The Word files of a draft's version, which an officer may change before the PDF is made.

Revision ID: 3b7d9e2f5a18
Revises: 8d5a2c7e1f46
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "3b7d9e2f5a18"
down_revision = "8d5a2c7e1f46"
branch_labels = None
depends_on = None

TABLE = "tender_draft_versions"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column("word_files", postgresql.JSONB(), nullable=True))
    op.add_column(
        TABLE, sa.Column("word_revision", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column(TABLE, sa.Column("word_saved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(TABLE, sa.Column("pdf_revision", sa.Integer(), nullable=True))
    op.add_column(TABLE, sa.Column("word_changes", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    for name in ("word_changes", "pdf_revision", "word_saved_at", "word_revision", "word_files"):
        op.drop_column(TABLE, name)
