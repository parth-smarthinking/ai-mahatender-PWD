"""Page ranges: one uploaded PDF that holds many documents.

Revision ID: 2f6b9c81d4e7
Revises: 7c1d5e2a9f40
"""

import sqlalchemy as sa
from alembic import op

revision = "2f6b9c81d4e7"
down_revision = "7c1d5e2a9f40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("part_of", sa.Uuid(), nullable=True))
    op.add_column("documents", sa.Column("page_from", sa.Integer(), nullable=True))
    op.add_column("documents", sa.Column("page_to", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_documents_part_of_documents"),
        "documents",
        "documents",
        ["part_of"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f("ix_documents_part_of"), "documents", ["part_of"])
    op.create_check_constraint(
        op.f("ck_documents_part_pages"),
        "documents",
        "(part_of IS NULL AND page_from IS NULL AND page_to IS NULL) OR "
        "(part_of IS NOT NULL AND page_from >= 1 AND page_to >= page_from)",
    )
    # A part shares its file with the upload it belongs to; two uploads never share one.
    op.drop_constraint(op.f("uq_documents_storage_key"), "documents", type_="unique")
    op.create_index(
        "uq_documents_storage_key",
        "documents",
        ["storage_key"],
        unique=True,
        postgresql_where=sa.text("part_of IS NULL"),
    )


def downgrade() -> None:
    op.execute("DELETE FROM documents WHERE part_of IS NOT NULL")
    op.drop_index("uq_documents_storage_key", table_name="documents")
    op.create_unique_constraint(op.f("uq_documents_storage_key"), "documents", ["storage_key"])
    op.drop_constraint(op.f("ck_documents_part_pages"), "documents", type_="check")
    op.drop_index(op.f("ix_documents_part_of"), table_name="documents")
    op.drop_constraint(op.f("fk_documents_part_of_documents"), "documents", type_="foreignkey")
    op.drop_column("documents", "page_to")
    op.drop_column("documents", "page_from")
    op.drop_column("documents", "part_of")
