"""The long-lived half of a sign-in (see app/modules/identity/sessions.py)."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin


class RefreshToken(UUIDPrimaryKeyMixin, Base):
    """One refresh token. Each is used once and replaced; all the tokens that follow from one
    login share its `sign_in_id`, so they can be ended together."""

    __tablename__ = "refresh_tokens"

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    sign_in_id: Mapped[uuid.UUID] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # never the token itself
    # A hash of the user's password hash at login: another password, and the sign-in is over
    password_mark: Mapped[str] = mapped_column(String(64))
    remember: Mapped[bool]  # "Keep me signed in on this office computer"
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # of the whole sign-in
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
