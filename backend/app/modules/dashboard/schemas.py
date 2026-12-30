"""API shapes for the officer's overview screens."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.models import BidStatus, TenderSource, TenderStatus


class BidCounts(BaseModel):
    """Bids by their result. Withdrawn ones are not counted. Only what an officer decided
    counts as a result: what the system suggests is `pending`."""

    total: int = 0
    qualified: int = 0
    disqualified: int = 0
    needs_review: int = 0  # final, but its papers or checklist changed: verify it again
    waiting: int = 0  # a clarification or documents were asked for
    pending: int = 0


class BidsSoFar(BaseModel):
    """Bids by what their answers say so far: the officer's where there is one, else the
    system's. The final result only comes from the officer (BidCounts)."""

    qualified: int = 0
    to_check: int = 0  # unclear, waiting for the bidder, or to be verified again
    not_met: int = 0
    unchecked: int = 0  # no answers yet


# Where a tender stands. "drafting" is about drafts made with "Create tender".
TenderStage = Literal["bids_open", "technical", "prices", "awarded"]
Stage = Literal["drafting", "bids_open", "technical", "prices", "awarded"]
# The word shown for a tender. `status` alone doesn't say it: bidders are verified one by one,
# also while the tender's own status is still "draft".
TenderState = Literal[
    "draft", "published", "bid_closed", "under_evaluation", "evaluated", "awarded", "cancelled"
]


class Summary(BaseModel):
    tenders: int
    active_tenders: int  # not evaluated, awarded or cancelled
    bids: BidCounts  # without the bids of cancelled tenders
    attention: int  # how many items GET /dashboard/attention has
    attention_since: datetime | None  # since when the oldest of them waits, as far as known


class AttentionItem(BaseModel):
    kind: Literal["verify_again", "decide", "low_price", "upload_boq", "letter_failed"]
    tender_id: uuid.UUID
    reference_no: str
    bid_id: uuid.UUID  # "upload_boq": the first of the bids without one
    company: str
    undecided: int | None = None  # "decide": mandatory requirements still to decide
    missing: int | None = None  # "upload_boq": how many priced BOQs are not uploaded
    names: list[str] = []  # the first three: requirements to decide, or bidders without a BOQ
    since: datetime | None = None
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
    state: TenderState
    source: TenderSource
    estimated_cost: Decimal
    bid_submission_end: datetime | None
    region: str | None
    created_at: datetime
    bids: BidCounts
    so_far: BidsSoFar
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


class PipelineItem(BaseModel):
    id: uuid.UUID  # of the tender, or of the draft
    reference: str | None  # a draft: its notice number, if it has one
    title: str | None
    bids_close: datetime | None = None  # a draft has none yet
    bidders: int | None = None  # not the withdrawn ones; none for a draft


class PipelineStage(BaseModel):
    stage: Stage
    total: int
    newest: list[PipelineItem]


class Pipeline(BaseModel):
    stages: list[PipelineStage]  # all of them, in order


class ImportantDate(BaseModel):
    kind: Literal[
        "shortfall_reply",
        "bid_end",
        "prebid",
        "opening",  # of the bids: the papers name one date for both envelopes
        "technical_opening",
        "price_opening",
    ]
    on: date  # in India
    at: datetime | None  # if a time is known
    days_left: int
    is_new: bool  # the tender or the letter was added in the last two days
    tender_id: uuid.UUID
    reference_no: str
    title: str
    bid_id: uuid.UUID | None = None  # "shortfall_reply"
    company: str | None = None


class DateList(BaseModel):
    items: list[ImportantDate]


class ActivityItem(BaseModel):
    kind: Literal[
        "tender_added",
        "ai_read",
        "checklist_confirmed",
        "shortfall_sent",
        "finalized",
        "boq_uploaded",
        "ranked",
        "report_made",
        "draft_saved",
        "draft_approved",
    ]
    at: datetime
    by: str | None  # None: the system
    by_me: bool
    tender_id: uuid.UUID | None
    reference_no: str | None
    bid_id: uuid.UUID | None
    company: str | None
    draft_id: uuid.UUID | None
    notice_no: str | None
    number: int | None  # the version (checklist, draft) or how many pages were read
    status: str | None  # "finalized": the result


class ActivityList(BaseModel):
    items: list[ActivityItem]


PriceStage = Literal["technical", "prices", "awarded"]


class LowestPrice(BaseModel):
    company: str
    total: Decimal
    percent: Decimal | None  # against the estimated cost: -12.1 = 12.1% below it
    unusually_low: bool


class PriceTender(BaseModel):
    """One line of the price evaluation: how far it is, and L1 once the bids are ranked."""

    id: uuid.UUID
    reference_no: str
    title: str
    estimated_cost: Decimal
    stage: PriceStage
    bidders: int  # not the withdrawn ones
    qualified: int
    undecided: int  # without a final result that stands: until then prices stay sealed
    boqs: int  # priced BOQs uploaded, of the qualified bidders
    stale: bool  # ranked, but the technical results changed since: rank again
    lowest: list[LowestPrice]  # more than one if they tie; empty: not ranked


class PriceTenderPage(BaseModel):
    items: list[PriceTender]
    total: int
    limit: int
    offset: int


class ReportBids(BaseModel):
    """Bids by the result of the document check. Only an officer qualifies or disqualifies."""

    total: int
    qualified: int
    clarification: int
    disqualified: int
    pending: int


class ReportPrice(BaseModel):
    company: str
    label: str  # "L1", "L1 (tie)", "L2", ...
    total: Decimal
    percent: Decimal | None  # against the estimated cost
    unusually_low: bool


class ReportTender(BaseModel):
    id: uuid.UUID
    reference_no: str
    title: str
    stage: PriceStage
    bids: ReportBids
    final: bool  # every bid has a final result that stands: its report is not a draft
    prices: list[ReportPrice]  # lowest first; empty until the bids are ranked
    boq_items: int  # with a quantity, in the priced BOQs
    low_percent: Decimal | None  # a price further below the estimate than this is unusually low


class ReportReason(BaseModel):
    title: str  # of the requirement
    bidders: int


class ReportFigures(BaseModel):
    year: int  # 2026 = 1 April 2026 to 31 March 2027
    years: list[int]  # that can be chosen
    tenders: int  # added in the year, without the cancelled ones
    with_results: int  # of these: a bidder was checked
    bidders_checked: int
    documents_read: int  # of the bidders, by the AI
    qualified: int
    below_estimate: Decimal | None  # estimates minus L1, of the ranked tenders; None: none
    percent: Decimal | None  # their L1 against their estimates
    reasons: list[ReportReason]  # not met or unclear, the most common first (at most 10)
    items: list[ReportTender]  # tenders with results (at most 50)
