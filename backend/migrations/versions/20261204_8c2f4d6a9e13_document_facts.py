"""Saved careful readings of documents, found by file hash, pages, type and question version.

Revision ID: 8c2f4d6a9e13
Revises: 3e7a9c51b2d6
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "8c2f4d6a9e13"
down_revision = "3e7a9c51b2d6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_facts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("pages", sa.String(length=40), nullable=False),
        sa.Column("doc_type", sa.String(length=80), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("extracted", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_facts")),
        sa.UniqueConstraint(
            "sha256",
            "pages",
            "doc_type",
            "version",
            name=op.f("uq_document_facts_sha256_pages_doc_type_version"),
        ),
    )


def downgrade() -> None:
    op.drop_table("document_facts")
