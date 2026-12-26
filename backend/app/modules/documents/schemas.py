"""API shapes for uploaded files, their parts and where values are on a page."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models import DocumentStatus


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
