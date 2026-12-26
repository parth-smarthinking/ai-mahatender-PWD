"""The handwritten signatures found in a bidder's files, and what the officer said of each."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, LargeBinary, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import SignatureStatus, SignerSide, str_enum


class BidSignature(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Found by app/modules/signatures/jobs/find_signatures.py; deleted with its file. An
    officer's decision has `decided_at`. `matched_id` without it: decided like that
    other signature, because the two look almost the same (app/modules/signatures/review.py)."""

    __tablename__ = "bid_signatures"

    bid_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bids.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    page: Mapped[int]
    box: Mapped[list[float]] = mapped_column(JSONB)  # left, top, right, bottom: shares (0-1)
    label: Mapped[str] = mapped_column(String(60), default="")  # the word next to it: "Director"
    side: Mapped[SignerSide] = mapped_column(str_enum(SignerSide, "signer_side"))
    picture: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)  # JPEG, cut from the page
    strokes: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)  # PNG, to compare with
    # {id of another signature of this bid: how alike}, only the ones that look alike
    alike: Mapped[dict[str, float]] = mapped_column(JSONB, default=dict, server_default="{}")

    status: Mapped[SignatureStatus] = mapped_column(
        str_enum(SignatureStatus, "signature_status"), default=SignatureStatus.REVIEW
    )
    matched_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("bid_signatures.id", ondelete="SET NULL")
    )
    decided_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
