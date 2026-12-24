"""Shortfall: documents missing from a bid, asked for by email. New bid status 'shortfall'.

Revision ID: 6d1f8b3a4c27
Revises: 8c2f4d6a9e13
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "6d1f8b3a4c27"
down_revision = "8c2f4d6a9e13"
branch_labels = None
depends_on = None

BEFORE = (
    "'submitted', 'under_evaluation', 'clarification_requested', 'qualified', "
    "'disqualified', 'withdrawn'"
)
AFTER = BEFORE + ", 'shortfall'"


def _bid_statuses(values: str) -> None:
    # Statuses are text + CHECK, not a PostgreSQL ENUM: swap the constraint.
    op.drop_constraint(op.f("ck_bids_bid_status"), "bids", type_="check")
    op.create_check_constraint(op.f("ck_bids_bid_status"), "bids", f"status IN ({values})")


def upgrade() -> None:
    _bid_statuses(AFTER)
    op.create_table(
        "bid_shortfalls",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("bid_id", sa.Uuid(), nullable=False),
        sa.Column("missing", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("reply_by", sa.Date(), nullable=True),
        sa.Column(
            "email_status",
            sa.Enum(
                "queued",
                "sent",
                "failed",
                name="email_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("email_error", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["bid_id"], ["bids.id"], name=op.f("fk_bid_shortfalls_bid_id_bids"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_bid_shortfalls_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["resolved_by"],
            ["users.id"],
            name=op.f("fk_bid_shortfalls_resolved_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bid_shortfalls")),
        sa.UniqueConstraint("bid_id", name=op.f("uq_bid_shortfalls_bid_id")),
    )


def downgrade() -> None:
    op.drop_table("bid_shortfalls")
    op.execute("UPDATE bids SET status = 'clarification_requested' WHERE status = 'shortfall'")
    _bid_statuses(BEFORE)
