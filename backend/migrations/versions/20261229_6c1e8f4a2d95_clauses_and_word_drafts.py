"""Clauses with their kinds of work, and drafts built from them as Word documents.

Revision ID: 6c1e8f4a2d95
Revises: 4e8b1d6c3f70
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "6c1e8f4a2d95"
down_revision = "4e8b1d6c3f70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "clauses",
        sa.Column("division", sa.String(length=60), nullable=False),
        sa.Column("format", sa.String(length=20), nullable=False),
        sa.Column("section", sa.String(length=60), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("locked", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("match_all", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("updated_by_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_id"], ["users.id"], name=op.f("fk_clauses_updated_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_clauses")),
        sa.UniqueConstraint(
            "division", "format", "section", "sort_order",
            name=op.f("uq_clauses_place"), deferrable=True, initially="DEFERRED",
        ),
    )  # fmt: skip
    op.create_index(op.f("ix_clauses_division"), "clauses", ["division"])
    op.create_index(op.f("ix_clauses_format"), "clauses", ["format"])
    op.create_table(
        "clause_labels",
        sa.Column("clause_id", sa.Uuid(), nullable=False),
        sa.Column("work_type", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(
            ["clause_id"], ["clauses.id"], name=op.f("fk_clause_labels_clause_id_clauses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("clause_id", "work_type", name=op.f("pk_clause_labels")),
    )  # fmt: skip

    op.add_column("tender_drafts", sa.Column("division", sa.String(length=60), nullable=True))
    op.add_column("tender_drafts", sa.Column("dtp_format", sa.String(length=20), nullable=True))
    op.add_column("tender_drafts", sa.Column("office", sa.String(length=60), nullable=True))
    op.add_column(
        "tender_drafts",
        sa.Column("work_types", postgresql.JSONB(), server_default="[]", nullable=False),
    )
    op.add_column(
        "tender_draft_versions",
        sa.Column("engine", sa.String(length=20), server_default="stamp", nullable=False),
    )
    op.add_column(
        "tender_draft_versions", sa.Column("printed_clauses", postgresql.JSONB(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("tender_draft_versions", "printed_clauses")
    op.drop_column("tender_draft_versions", "engine")
    for column in ("work_types", "office", "dtp_format", "division"):
        op.drop_column("tender_drafts", column)
    op.drop_table("clause_labels")
    op.drop_index(op.f("ix_clauses_format"), table_name="clauses")
    op.drop_index(op.f("ix_clauses_division"), table_name="clauses")
    op.drop_table("clauses")
