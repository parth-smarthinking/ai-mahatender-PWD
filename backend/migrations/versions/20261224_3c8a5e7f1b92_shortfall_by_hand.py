"""bid_shortfalls: the letter can be given by hand, so the email is optional.

Revision ID: 3c8a5e7f1b92
Revises: 9d2b6f4c8e10
"""

import sqlalchemy as sa
from alembic import op

revision = "3c8a5e7f1b92"
down_revision = "9d2b6f4c8e10"
branch_labels = None
depends_on = None

CHECK = "ck_bid_shortfalls_email_status"


def _allow(*values: str) -> None:
    op.drop_constraint(op.f(CHECK), "bid_shortfalls", type_="check")
    listed = ", ".join(f"'{value}'" for value in values)
    op.create_check_constraint(op.f(CHECK), "bid_shortfalls", f"email_status IN ({listed})")


def upgrade() -> None:
    op.alter_column("bid_shortfalls", "email", existing_type=sa.String(length=320), nullable=True)
    _allow("queued", "sent", "failed", "by_hand")


def downgrade() -> None:
    """A letter given by hand has no address: it is kept as a failed email without one."""
    op.execute(
        "UPDATE bid_shortfalls SET email_status = 'failed', email = '', "
        "email_error = 'given by hand' WHERE email_status = 'by_hand'"
    )
    _allow("queued", "sent", "failed")
    op.alter_column("bid_shortfalls", "email", existing_type=sa.String(length=320), nullable=False)
