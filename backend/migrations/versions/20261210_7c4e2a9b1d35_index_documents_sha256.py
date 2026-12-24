"""Index documents.sha256: find the same file read before (app/services/reuse.py).

Revision ID: 7c4e2a9b1d35
Revises: 5f3a1c8e2d47
"""

from alembic import op

revision = "7c4e2a9b1d35"
down_revision = "5f3a1c8e2d47"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(op.f("ix_documents_sha256"), "documents", ["sha256"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_documents_sha256"), table_name="documents")
