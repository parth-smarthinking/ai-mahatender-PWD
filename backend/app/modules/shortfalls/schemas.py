"""API shapes for a bid's shortfall (documents asked for from the bidder by email or letter)."""

import uuid
from datetime import date, datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.models import EmailStatus
from app.modules.documents.schemas import DocumentRead

# Simple, practical check (one @, a dot in the domain, no spaces); the mail server has the
# final word, and a refused address shows up as a failed email.
EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


def _can_still_reply(value: date) -> date:
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    if not today <= value <= today + timedelta(days=365):
        raise ValueError("the reply date must be from today to one year ahead")
    return value


ReplyDate = Annotated[date, AfterValidator(_can_still_reply)]


class MissingItem(BaseModel):
    name: str = Field(min_length=2, max_length=300)
    reason: str = Field(default="", max_length=600)  # why it is asked for; the bidder reads it
    criterion_id: uuid.UUID | None = None  # the checklist requirement it came from, if any


class SuggestedItem(BaseModel):
    """A requirement that is not met or not clear, with a reason the officer can edit."""

    criterion_id: uuid.UUID
    name: str
    reason: str
    status: str
    ticked: bool = True  # false: the system finds it in order now, only an older answer is open


class MissingRead(MissingItem):
    received: bool = False
    documents: list[uuid.UUID] = Field(default_factory=list)  # files uploaded for it


class ShortfallCreate(BaseModel):
    # None: the officer gives the bidder the downloaded letter
    email: str | None = Field(default=None, max_length=320, pattern=EMAIL)
    missing: list[MissingItem] = Field(min_length=1, max_length=50)
    reply_by: ReplyDate | None = None


class ShortfallPreviewIn(BaseModel):
    missing: list[MissingItem] = Field(default_factory=list, max_length=50)
    reply_by: ReplyDate | None = None


class LetterPreview(BaseModel):
    """What the letter says, part by part, as the Word and PDF files say it (letter.py)."""

    office: str
    before: list[tuple[str, str]]  # ("Date", "24-12-2026"), above the text
    opening: str
    rows: list[list[str]]  # number, document, status, reason, tender page
    closing: list[str]
    sign: list[str]


class ShortfallPreview(BaseModel):
    subject: str
    text: str
    letter: LetterPreview | None = None


class ShortfallResend(BaseModel):
    email: str | None = Field(default=None, max_length=320, pattern=EMAIL)  # a corrected address


class ShortfallRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    bid_id: uuid.UUID
    missing: list[MissingRead]
    email: str | None
    reply_by: date | None
    email_status: EmailStatus
    email_error: str | None
    sent_at: datetime | None
    created_at: datetime
    resolved_at: datetime | None
    # Files uploaded to the bid since the shortfall was sent: the remaining documents
    documents: list[DocumentRead] = Field(default_factory=list)
