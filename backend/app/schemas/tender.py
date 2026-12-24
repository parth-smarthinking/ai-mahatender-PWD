"""API shapes for tenders, bids, documents and jobs."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import BidStatus, DocumentStatus, JobStatus, TenderSource, TenderStatus
from app.schemas.text import OneLine, PossibleYear

PossibleDate = Annotated[datetime, PossibleYear]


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


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tender_id: uuid.UUID
    bid_id: uuid.UUID | None
    doc_type: str | None
    original_filename: str
    content_type: str
    size_bytes: int
    sha256: str
    status: DocumentStatus
    quality: dict[str, Any]
    # What the AI read (step 5): doc_type, classification, fields with value/page/quote/
    # confidence, issues, low_confidence_fields, pages, ai usage. {} until extraction runs.
    extracted: dict[str, Any]
    reviewed_facts: dict[str, Any]
    created_at: datetime
    # A document inside a merged PDF: the uploaded file and its pages there.
    part_of: uuid.UUID | None = None
    page_from: int | None = None
    page_to: int | None = None


class HighlightRead(BaseModel):
    """One thing the AI read from a document, and where its words are on the page."""

    name: str  # "title" (the document's own name) or a field, e.g. "completed_value_inr"
    value: Any
    page: int
    # [left, top, right, bottom] of each line, as shares (0-1) of the page. []: not found
    boxes: list[tuple[float, float, float, float]]


class DocumentPart(BaseModel):
    doc_type: str = Field(pattern=r"^[a-z][a-z0-9_]{2,79}$")
    page_from: int = Field(ge=1)
    page_to: int = Field(ge=1)


class DocumentParts(BaseModel):
    # All documents in the file. Empty: the file is one document after all.
    parts: list[DocumentPart] = Field(max_length=1000)


class DocumentUploaded(BaseModel):
    document: DocumentRead
    job_id: uuid.UUID  # poll GET /api/v1/jobs/{job_id} to follow the background work


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    status: JobStatus
    progress: int
    result: dict[str, Any] | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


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
