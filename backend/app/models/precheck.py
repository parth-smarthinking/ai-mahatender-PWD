"""A bidder's pre-submission check: their own trial run before submitting on Mahatenders.

Private to the bidder's company. Officers never see pre-checks or their documents, so the
evaluation can't use them and bidders can try freely.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.organization import Company
    from app.models.tender import Tender


class Precheck(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "prechecks"

    tender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), index=True
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # Last checklist computed (see app/modules/prechecks/check.py); {} until the first run.
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    tender: Mapped["Tender"] = relationship(lazy="raise")
    company: Mapped["Company"] = relationship(lazy="raise")
