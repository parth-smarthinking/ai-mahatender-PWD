"""jobs: when a job's message is to be sent (again), so a lost one is noticed.

Existing rows get the default too: an unfinished job of the last day is offered to the worker
again half a minute after this migration; the others are never looked at.

Revision ID: 4e8b1d6c3f70
Revises: 7a4d2c9b1e63
"""

import sqlalchemy as sa
from alembic import op

revision = "4e8b1d6c3f70"
down_revision = "7a4d2c9b1e63"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column("dispatch_attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "jobs",
        sa.Column(
            "next_dispatch_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now() + interval '30 seconds'"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_jobs_to_dispatch",
        "jobs",
        ["next_dispatch_at"],
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )


def downgrade() -> None:
    op.drop_index("ix_jobs_to_dispatch", table_name="jobs")
    op.drop_column("jobs", "next_dispatch_at")
    op.drop_column("jobs", "dispatch_attempts")
