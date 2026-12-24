"""bid_signatures: the signatures found in a bidder's files and the officer's decisions.

Revision ID: 5f1c9e2d7a40
Revises: 3c8a5e7f1b92
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "5f1c9e2d7a40"
down_revision = "3c8a5e7f1b92"
branch_labels = None
depends_on = None

STATUSES = ("review", "approved", "matched", "rejected", "not_signature")
SIDES = ("bidder", "department", "other")


def _one_of(values: tuple[str, ...], name: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=40)


def upgrade() -> None:
    now = sa.text("now()")
    op.create_table(
        "bid_signatures",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("bid_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("box", postgresql.JSONB(), nullable=False),
        sa.Column("label", sa.String(length=60), nullable=False),
        sa.Column("side", _one_of(SIDES, "signer_side"), nullable=False),
        sa.Column("picture", sa.LargeBinary(), nullable=False),
        sa.Column("strokes", sa.LargeBinary(), nullable=False),
        sa.Column("alike", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("status", _one_of(STATUSES, "signature_status"), nullable=False),
        sa.Column("matched_id", sa.Uuid(), nullable=True),
        sa.Column("decided_by_id", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.ForeignKeyConstraint(["bid_id"], ["bids.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["matched_id"], ["bid_signatures.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["decided_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_bid_signatures_bid_id"), "bid_signatures", ["bid_id"])
    op.create_index(op.f("ix_bid_signatures_document_id"), "bid_signatures", ["document_id"])


def downgrade() -> None:
    op.drop_table("bid_signatures")
