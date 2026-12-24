"""Tender region: the PWD region (domain/regions.yaml), for filtering tenders.

Revision ID: 2b7e9d4f1a63
Revises: 6d1f8b3a4c27
"""

import sqlalchemy as sa
from alembic import op

revision = "2b7e9d4f1a63"
down_revision = "6d1f8b3a4c27"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenders", sa.Column("region", sa.String(length=40), nullable=True))
    op.create_index(op.f("ix_tenders_region"), "tenders", ["region"])


def downgrade() -> None:
    op.drop_index(op.f("ix_tenders_region"), table_name="tenders")
    op.drop_column("tenders", "region")
