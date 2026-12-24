"""API shapes for price evaluation."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator


def _clean(value: str) -> str:
    return " ".join(value.split())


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


class PriceRank(BaseModel):
    bid_id: uuid.UUID
    company: str
    rank: int  # 1 = L1
    tie: bool
    label: str  # "L1", "L1 (tie)", "L2", ...
    total: Decimal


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
