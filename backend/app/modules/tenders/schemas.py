"""API shapes for tenders and the papers they are made from."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import TenderSource, TenderStatus
from app.schemas.text import OneLine, PossibleDate


class TenderCreate(BaseModel):
    reference_no: Annotated[str, OneLine] = Field(min_length=3, max_length=100)
    title: Annotated[str, OneLine] = Field(min_length=3, max_length=500)
    # Lowercase words with underscores, e.g. "pwd_electrical". Free text, not a fixed list:
    # adding a department later must not need a code change here.
    work_category: str = Field(default="pwd_electrical", pattern=r"^[a-z][a-z0-9_]{2,59}$")
    estimated_cost: Decimal = Field(gt=0, max_digits=16, decimal_places=2)
    emd_amount: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    bid_submission_end: PossibleDate | None = None
    completion_months: int | None = Field(default=None, gt=0, le=120)
    # PWD region code (domain/regions.yaml); checked against the list when saved
    region: str | None = Field(default=None, pattern=r"^[a-z][a-z_]{1,39}$")
    # Only admins choose; officers always create in their own department.
    department_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _emd_below_cost(self) -> Self:
        if self.emd_amount is not None and self.emd_amount > self.estimated_cost:
            raise ValueError("the earnest money can't be more than the estimated cost")
        return self


class TenderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    department_id: uuid.UUID
    reference_no: str
    title: str
    work_category: str
    status: TenderStatus
    estimated_cost: Decimal
    emd_amount: Decimal | None
    bid_submission_end: datetime | None
    completion_months: int | None
    region: str | None = None
    created_at: datetime
    source: TenderSource = TenderSource.UPLOADED  # "generated": made by Create tender
    draft_id: uuid.UUID | None = None  # the draft that made it
    # Other notice values; "from_draft" = {version, approved, template, values} if generated
    details: dict[str, Any] = Field(default_factory=dict)


class TenderRegion(BaseModel):
    region: str | None = Field(default=None, pattern=r"^[a-z][a-z_]{1,39}$")  # None: not set


class FoundValue(BaseModel):
    """A detail read from a tender paper, and where it is printed."""

    value: str
    quote: str
    file: str | None  # None: found, but not on which page
    page: int | None  # None: an Excel file


class PaperRead(BaseModel):
    name: str
    position: int  # among the files as they were sent (from 0): names may repeat
    kinds: list[str]  # notice, dtp, boq
    kinds_found: bool  # False: nothing in the file says it; the usual contents are given
    pages: int | None
    scanned_pages: int  # pages without text, which cannot be read
    readable: bool  # False: locked or broken


class PapersRead(BaseModel):
    files: list[PaperRead]  # a file sent twice is listed once
    # reference_no, title, estimated_cost, emd, bid_end, completion_months: those found
    values: dict[str, FoundValue]
    region: str | None
    several_works: bool  # the papers list more than one work: the values are the first one's
    duplicate: dict[str, str | None] | None  # a tender with this reference exists
    same_files: dict[str, str | None] | None  # ... or one made from the same file
