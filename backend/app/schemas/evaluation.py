"""API shapes for the evaluation."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import AwareDatetime, BaseModel, Field

from app.models import BidStatus, ResultStatus
from app.schemas.criteria import ClauseReference
from app.schemas.text import PossibleYear
from app.services.evaluation import Overall


class ResultRead(BaseModel):
    criterion_id: uuid.UUID
    area: str = "legal"  # one of the four major checks (app/criteria/areas.py)
    mandatory: bool = True
    code: str
    title: str
    check: str | None = None  # the standard check, if it is one: the screen has a name for it
    clause: ClauseReference | None = None
    clause_quote: str | None = None  # the tender's own words on that page
    final_status: ResultStatus
    system_status: ResultStatus
    system_reason: str
    details: dict[str, Any]
    evidence: list[dict[str, Any]]
    officer_status: ResultStatus | None
    officer_note: str | None
    decided_by_id: uuid.UUID | None
    decided_at: datetime | None
    system_changed_since_decision: bool
    evaluated_at: datetime


class AICheck(BaseModel):
    """The AI's comparison of the bidder's files with the whole checklist."""

    status: str  # "none" | "queued" | "reading" | "done" | "failed" | "skipped"
    running: bool = False
    progress: int = 0
    pages: int = 0  # pages compared
    to_read: int = 0  # pages that would be sent to the AI if it is started now
    unread: list[dict[str, Any]] = []
    information: dict[str, dict[str, Any]] = {}


class BidEvaluation(BaseModel):
    bid_id: uuid.UUID
    company: str
    official_bid_id: str | None = None
    checklist_version: int | None = None
    verification_dirty: bool = False
    bid_status: BidStatus
    suggested: Overall  # from the final answers so far
    failing: list[str]
    unclear: list[str]
    undecided: list[str]
    results: list[ResultRead]
    bidder_ai: bool = False  # may the AI read this bidder's files?
    ai_check: AICheck | None = None


class TenderEvaluation(BaseModel):
    tender_id: uuid.UUID
    tender_status: str
    criteria: list[str]  # codes, in order: the columns of the matrix
    bids: list[BidEvaluation]


class Decision(BaseModel):
    status: ResultStatus
    # Required when the officer's answer differs from the system's (checked in the route).
    note: str | None = Field(default=None, max_length=4000)


class AcceptAll(BaseModel):
    note: str | None = Field(default=None, max_length=4000)


class PassTogether(BaseModel):
    """The items of one major check that the officer passes at once, exactly as they saw them."""

    criteria: list[uuid.UUID] = Field(min_length=1, max_length=500)
    # Required when one of them was not a pass already (checked in the route).
    note: str | None = Field(default=None, max_length=4000)


class VerificationRun(BaseModel):
    documents_complete: bool = False


class ChecklistItem(BaseModel):
    id: uuid.UUID
    params: dict[str, Any] = Field(default_factory=dict)  # only the values shown on the screen


class ConfirmAndVerify(BaseModel):
    """The checklist exactly as the officer saw it, with the values they entered."""

    bid_submission_end: Annotated[AwareDatetime, PossibleYear]
    items: list[ChecklistItem] = Field(min_length=1)
