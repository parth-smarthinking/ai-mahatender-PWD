"""Back to the old AI workflow: drop the tables of the reverted AI cost optimisation.

`llm_usage` (one row per AI call) and `document_facts` (saved document readings) were added
on 2026-12-04 (migrations 3e7a9c51b2d6 and 8c2f4d6a9e13) and are unused since that work was
reverted on 2026-12-10. Those migrations stay, because databases have applied them; this one
removes the tables. Downgrade recreates them empty, exactly as they were.

Revision ID: 5f3a1c8e2d47
Revises: 2b7e9d4f1a63
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "5f3a1c8e2d47"
down_revision = "2b7e9d4f1a63"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("document_facts")
    op.drop_index(op.f("ix_llm_usage_bid_id"), table_name="llm_usage")
    op.drop_index(op.f("ix_llm_usage_tender_id"), table_name="llm_usage")
    op.drop_index(op.f("ix_llm_usage_job_id"), table_name="llm_usage")
    op.drop_index(op.f("ix_llm_usage_created_at"), table_name="llm_usage")
    op.drop_table("llm_usage")


def downgrade() -> None:
    op.create_table(
        "llm_usage",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("job_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=200), nullable=True),
        sa.Column("step", sa.String(length=120), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("tier", sa.String(length=20), nullable=True),
        sa.Column("effort", sa.String(length=20), nullable=True),
        sa.Column("outcome", sa.String(length=20), nullable=False),
        sa.Column("error", sa.String(length=120), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("cached_input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("reasoning_tokens", sa.Integer(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=True),
        sa.Column("fallback", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("seconds", sa.Float(), nullable=False),
        sa.Column("cost_usd", sa.Numeric(precision=14, scale=8), nullable=True),
        sa.Column("prices_version", sa.String(length=60), nullable=False),
        sa.Column("tender_id", sa.Uuid(), nullable=True),
        sa.Column("bid_id", sa.Uuid(), nullable=True),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.id"],
            name=op.f("fk_llm_usage_job_id_jobs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llm_usage")),
    )
    op.create_index(op.f("ix_llm_usage_created_at"), "llm_usage", ["created_at"])
    op.create_index(op.f("ix_llm_usage_job_id"), "llm_usage", ["job_id"])
    op.create_index(op.f("ix_llm_usage_tender_id"), "llm_usage", ["tender_id"])
    op.create_index(op.f("ix_llm_usage_bid_id"), "llm_usage", ["bid_id"])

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
