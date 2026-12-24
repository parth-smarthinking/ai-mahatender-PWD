"""Single bidder verification and immutable checklist versions.

Revision ID: 0cab923d41f2
Revises: 5dab13d1c206
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0cab923d41f2"
down_revision = "5dab13d1c206"
branch_labels = None
depends_on = None


def _result_constraints(allow_na: bool) -> None:
    values = "'MET', 'NOT_MET', 'UNCLEAR'"
    if allow_na:
        values += ", 'NOT_APPLICABLE'"
    for name in ("system_status", "officer_status"):
        key = op.f(f"ck_criterion_results_{name}")
        op.drop_constraint(key, "criterion_results", type_="check")
        op.create_check_constraint(key, "criterion_results", f"{name} IN ({values})")


def upgrade() -> None:
    op.create_table(
        "tender_checklists",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tender_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("sources", postgresql.JSONB(), nullable=False),
        sa.Column("tender_values", postgresql.JSONB(), nullable=False),
        sa.Column("confirmed_by_id", sa.Uuid()),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("superseded_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["tender_id"], ["tenders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["confirmed_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("tender_id", "version"),
    )
    op.create_index(
        "uq_tender_checklists_active",
        "tender_checklists",
        ["tender_id"],
        unique=True,
        postgresql_where=sa.text("superseded_at IS NULL"),
    )
    op.add_column("criteria", sa.Column("checklist_id", sa.Uuid()))
    op.create_foreign_key(
        op.f("fk_criteria_checklist_id_tender_checklists"),
        "criteria",
        "tender_checklists",
        ["checklist_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.add_column("criteria", sa.Column("clause", postgresql.JSONB()))
    op.add_column(
        "criteria", sa.Column("mandatory", sa.Boolean(), server_default="true", nullable=False)
    )
    op.drop_constraint(op.f("uq_criteria_tender_id_code"), "criteria", type_="unique")
    op.create_unique_constraint(
        op.f("uq_criteria_checklist_id_code"),
        "criteria",
        ["checklist_id", "code"],
    )
    op.create_index(
        "uq_criteria_draft_code",
        "criteria",
        ["tender_id", "code"],
        unique=True,
        postgresql_where=sa.text("checklist_id IS NULL"),
    )
    op.add_column("bids", sa.Column("official_bid_id", sa.String(100)))
    op.add_column(
        "bids",
        sa.Column("verification_dirty", sa.Boolean(), server_default="false", nullable=False),
    )
    op.create_unique_constraint(
        op.f("uq_bids_tender_id_official_bid_id"),
        "bids",
        ["tender_id", "official_bid_id"],
    )
    op.add_column(
        "documents",
        sa.Column("reviewed_facts", postgresql.JSONB(), server_default="{}", nullable=False),
    )
    _result_constraints(allow_na=True)


def downgrade() -> None:
    count = op.get_bind().scalar(sa.text("SELECT count(*) FROM tender_checklists"))
    if count:
        raise RuntimeError("Cannot downgrade while confirmed checklist versions exist")
    _result_constraints(allow_na=False)
    op.drop_column("documents", "reviewed_facts")
    op.drop_constraint(op.f("uq_bids_tender_id_official_bid_id"), "bids", type_="unique")
    op.drop_column("bids", "verification_dirty")
    op.drop_column("bids", "official_bid_id")
    op.drop_index("uq_criteria_draft_code", table_name="criteria")
    op.drop_constraint(op.f("uq_criteria_checklist_id_code"), "criteria", type_="unique")
    op.create_unique_constraint(
        op.f("uq_criteria_tender_id_code"),
        "criteria",
        ["tender_id", "code"],
    )
    op.drop_column("criteria", "mandatory")
    op.drop_column("criteria", "clause")
    op.drop_constraint(
        op.f("fk_criteria_checklist_id_tender_checklists"),
        "criteria",
        type_="foreignkey",
    )
    op.drop_column("criteria", "checklist_id")
    op.drop_table("tender_checklists")
