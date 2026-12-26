"""API shapes for the officer's overview screens."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.models import BidStatus, TenderStatus


class BidCounts(BaseModel):
    """Bids by their result. Withdrawn ones are not counted. Only what an officer decided
    counts as a result: what the system suggests is `pending`."""

    total: int = 0
    qualified: int = 0
    disqualified: int = 0
    needs_review: int = 0  # final, but its papers or checklist changed: verify it again
    waiting: int = 0  # a clarification or documents were asked for
    pending: int = 0


class Summary(BaseModel):
    tenders: int
    active_tenders: int  # not evaluated, awarded or cancelled
    bids: BidCounts  # without the bids of cancelled tenders
    attention: int  # how many items GET /dashboard/attention has


class AttentionItem(BaseModel):
    kind: Literal["verify_again", "decide", "low_price"]
    tender_id: uuid.UUID
    reference_no: str
    bid_id: uuid.UUID
    company: str
    undecided: int | None = None  # "decide": mandatory requirements still to decide
    percent_below: Decimal | None = None  # "low_price": below the estimated cost


class AttentionPage(BaseModel):
    items: list[AttentionItem]
    total: int
    limit: int
    offset: int


class Lowest(BaseModel):
    bid_id: uuid.UUID
    company: str
    label: str  # "L1", or "L1 (tie)"
    total: Decimal


class RankingState(BaseModel):
    at: datetime
    stale: bool  # the technical results changed since: rank again
    lowest: list[Lowest]  # more than one if they tie


class TenderOverview(BaseModel):
    id: uuid.UUID
    reference_no: str
    title: str
    status: TenderStatus
    estimated_cost: Decimal
    bid_submission_end: datetime | None
    region: str | None
    created_at: datetime
    bids: BidCounts
    ranking: RankingState | None  # None: not ranked yet


class TenderPage(BaseModel):
    items: list[TenderOverview]
    total: int
    limit: int
    offset: int


class BidOverview(BaseModel):
    """One line of a tender's bid list."""

    id: uuid.UUID
    company: str
    official_bid_id: str | None
    status: BidStatus
    needs_review: bool
    undecided: int
    documents: int  # files as uploaded
    documents_pending: int  # still being checked or read
    quoted_amount: Decimal | None


class BidPage(BaseModel):
    items: list[BidOverview]
    total: int
    limit: int
    offset: int
