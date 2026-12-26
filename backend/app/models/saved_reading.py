"""What the AI read in a bidder's file or answered about it, kept after the file is deleted."""

from typing import Any

from sqlalchemy import String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class SavedReading(TimestampMixin, Base):
    """One AI reading under its reading key (app/modules/documents/reuse.py), so that the same file
    uploaded again is not read again. Never what an officer answered or decided."""

    __tablename__ = "saved_readings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    reading: Mapped[dict[str, Any]] = mapped_column(JSONB)
