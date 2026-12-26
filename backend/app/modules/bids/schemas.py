"""API shapes for bids and the companies behind them."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import BidStatus
from app.schemas.text import OneLine, PossibleDate


class CompanyIn(BaseModel):
    name: Annotated[str, OneLine] = Field(min_length=2, max_length=300)
    pan: str | None = Field(default=None, pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]$")
    gstin: str | None = Field(default=None, pattern=r"^[0-9]{2}[A-Z0-9]{13}$")

    @model_validator(mode="after")
    def _gstin_holds_the_pan(self) -> Self:
        if self.pan and self.gstin and self.gstin[2:12] != self.pan:
            raise ValueError("this GSTIN belongs to another PAN (its characters 3 to 12)")
        return self


class CompanyRead(BaseModel):
    """Saved companies are shown as they are, without CompanyIn's rules for new ones."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    pan: str | None
    gstin: str | None


class BidCreate(BaseModel):
    company: CompanyIn
    submitted_at: PossibleDate | None = None
    official_bid_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")


class BidIdentification(BaseModel):
    official_bid_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")


class BidRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tender_id: uuid.UUID
    company: CompanyRead
    official_bid_id: str | None
    status: BidStatus
    submitted_at: datetime | None
    quoted_amount: Decimal | None
