"""A shortfall: documents missing from a bid, asked for from the bidder by email or letter.

    bids ──1:1── bid_shortfalls   (bid_id is unique: a bid has at most one shortfall)

While the shortfall is open (resolved_at is NULL) the bid's status is `shortfall`. The bidder
sends the remaining files, the officer uploads them and verifies them ("Verify remaining"),
which sets resolved_at and puts the bid back under evaluation. Deleting the bid deletes it.
"""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import Date, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import EmailStatus, str_enum


class BidShortfall(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bid_shortfalls"

    bid_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bids.id", ondelete="CASCADE"), unique=True
    )
    # [{"name": "...", "reason": "...", "criterion_id": "..." | None, "received": bool}]
    missing: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    # Typed by the officer in the popup; none if the letter is given by hand
    email: Mapped[str | None] = mapped_column(String(320))
    reply_by: Mapped[date | None] = mapped_column(Date)
    email_status: Mapped[EmailStatus] = mapped_column(
        str_enum(EmailStatus, "email_status"), default=EmailStatus.QUEUED
    )
    email_error: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
