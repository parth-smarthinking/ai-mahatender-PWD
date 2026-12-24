"""Evaluation results: one row per bid per criterion.

Two answers live side by side on purpose:
- system_*  what the rule check found (re-calculated whenever evaluation is re-run)
- officer_* what the officer decided (never touched by a re-run)

The final answer is the officer's when there is one, otherwise the system's. Keeping both
is what lets anyone later see "the system said NOT_MET, the officer accepted it because...".
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import ResultStatus, str_enum

if TYPE_CHECKING:
    from app.models.tender import Bid, Criterion


class CriterionResult(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "criterion_results"
    __table_args__ = (UniqueConstraint("bid_id", "criterion_id"),)

    bid_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bids.id", ondelete="CASCADE"), index=True)
    criterion_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("criteria.id", ondelete="CASCADE"), index=True
    )

    system_status: Mapped[ResultStatus] = mapped_column(str_enum(ResultStatus, "system_status"))
    system_reason: Mapped[str] = mapped_column(Text)
    # The numbers the rule used, e.g. {"average": 5800000, "required_min": 6727250}
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # Where each fact came from: [{document_id, filename, field, page, quote, confidence}]
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    officer_status: Mapped[ResultStatus | None] = mapped_column(
        str_enum(ResultStatus, "officer_status")
    )
    officer_note: Mapped[str | None] = mapped_column(Text)
    decided_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set by a re-run when the system's answer changed after the officer decided.
    system_changed_since_decision: Mapped[bool] = mapped_column(
        default=False, server_default="false"
    )

    bid: Mapped["Bid"] = relationship(lazy="raise")
    criterion: Mapped["Criterion"] = relationship(lazy="raise")

    @property
    def final_status(self) -> ResultStatus:
        return self.officer_status or self.system_status
