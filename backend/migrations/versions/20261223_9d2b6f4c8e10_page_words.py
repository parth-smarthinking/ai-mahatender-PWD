"""page_words: the words of scanned pages, read once (app/services/page_words.py).

Revision ID: 9d2b6f4c8e10
Revises: 7c4e2a9b1d35
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "9d2b6f4c8e10"
down_revision = "7c4e2a9b1d35"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "page_words",
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("reader", sa.String(length=40), nullable=False),
        sa.Column("words", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_page_words_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("document_id", "page", "reader", name=op.f("pk_page_words")),
    )


def downgrade() -> None:
    op.drop_table("page_words")
