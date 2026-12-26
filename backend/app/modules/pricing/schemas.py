"""API shapes for price evaluation."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator


def _clean(value: str) -> str:
    return " ".join(value.split())


Blocker = Literal["ranked", "verify_again", "open_results", "none_qualified", "boq_missing"]


class PriceItem(BaseModel):
    sl: str
    description: str
    qty: Decimal | None
    unit: str
    estimated_rate: Decimal | None


class PriceBidder(BaseModel):
    """A qualified bid and its priced BOQ (if uploaded)."""

    bid_id: uuid.UUID
    company: str
    official_bid_id: str | None
    gstin: str | None
    total: Decimal | None
    file: str | None
    uploaded_by: str | None
    uploaded_at: datetime | None
    rates: list[Decimal | None] = []  # one per item of the sheet, in its order


class PriceRank(BaseModel):
    bid_id: uuid.UUID
    company: str
    rank: int  # 1 = L1
    tie: bool
    label: str  # "L1", "L1 (tie)", "L2", ...
    total: Decimal
    percent: Decimal | None = None  # against the estimated cost: -12.1 = 12.1% below it
    over_lowest: Decimal = Decimal(0)  # rupees more than L1
    unusually_low: bool = False  # further below the estimate than the template allows


class PriceRanking(BaseModel):
    at: datetime
    by: str
    # The technical results changed after ranking (a bid no longer qualified, or a new one):
    # rank again before downloading
    stale: bool
    order: list[PriceRank]


class PriceState(BaseModel):
    items: list[PriceItem]
    estimated_total: Decimal | None  # quantity x estimated rate, summed (when the BOQ has it)
    bidders: list[PriceBidder]
    can_rank: bool
    rank_blocker: str | None  # why "Rank bids" is not possible yet
    ranking: PriceRanking | None
    # The same reason as a word, for a screen that says it in Marathi too
    rank_blocker_kind: Blocker | None = None
    estimated_cost: Decimal | None = None  # of the tender
    low_percent: Decimal | None = None  # a price or a rate further below than this is marked
    # When the comparative statement of this ranking was last downloaded
    comparative_at: datetime | None = None


class PriceReopen(BaseModel):
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def _tidy(cls, value: str) -> str:
        return _clean(value)


class ComparativeCreate(BaseModel):
    office: str = Field(min_length=1, max_length=200)  # the first line of the sheet
    authority: str = Field(default="", max_length=200)  # "Tender Inviting Authority"

    @field_validator("office", "authority")
    @classmethod
    def _tidy(cls, value: str) -> str:
        return _clean(value)
