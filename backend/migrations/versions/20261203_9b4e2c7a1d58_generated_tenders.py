"""Tenders made by "Create tender" appear in the Tenders section: where a tender came from,
and which draft made it (one draft = one tender).

Revision ID: 9b4e2c7a1d58
Revises: 5a8e3d90b7c2
"""

import sqlalchemy as sa
from alembic import op

revision = "9b4e2c7a1d58"
down_revision = "5a8e3d90b7c2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Text plus a CHECK, like every other status column (app/models/enums.py str_enum).
    op.add_column(
        "tenders",
        sa.Column("source", sa.String(length=40), server_default="uploaded", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_tenders_tender_source"), "tenders", "source IN ('uploaded', 'generated')"
    )
    op.add_column("tenders", sa.Column("draft_id", sa.Uuid(), nullable=True))
    op.create_unique_constraint(op.f("uq_tenders_draft_id"), "tenders", ["draft_id"])
    op.create_foreign_key(
        op.f("fk_tenders_draft_id_tender_drafts"),
        "tenders",
        "tender_drafts",
        ["draft_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_tenders_draft_id_tender_drafts"), "tenders", type_="foreignkey")
    op.drop_constraint(op.f("uq_tenders_draft_id"), "tenders", type_="unique")
    op.drop_constraint(op.f("ck_tenders_tender_source"), "tenders", type_="check")
    op.drop_column("tenders", "draft_id")
    op.drop_column("tenders", "source")
