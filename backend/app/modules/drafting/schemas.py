"""API shapes for creating a tender from a template."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models import DraftStatus


class TemplateField(BaseModel):
    name: str
    label: str
    type: str
    required: bool
    default: str | None
    example: str | None
    help: str | None
    max_length: int | None
    pattern: str | None
    columns: list[dict[str, Any]] | None  # type "items": each row's columns


class TemplateStep(BaseModel):
    key: str
    title: str
    help: str | None
    fields: list[str]  # field names, in order


class TemplateRead(BaseModel):
    key: str
    title: str
    division: str
    version: int
    documents: dict[str, str]  # key -> title
    fields: list[TemplateField]
    steps: list[TemplateStep]  # the form, a few fields per screen; covers every field once


class DraftCreate(BaseModel):
    template_key: str
    text: str | None = Field(default=None, max_length=20000)
    department_id: uuid.UUID | None = None  # admins only; officers use their own


class ReadText(BaseModel):
    text: str = Field(min_length=3, max_length=20000)


class FieldsUpdate(BaseModel):
    # text for most fields; a list of rows for an "items" field (see tender_docs/items.py)
    values: dict[str, str | list[dict[str, Any]] | None]
    revision: int  # the draft revision you edited; a newer one means someone else changed it


class Approve(BaseModel):
    confirm: bool  # "I have reviewed the three documents and approve them"


class VersionSummary(BaseModel):
    number: int
    created_at: datetime
    draft_revision: int
    checks_ok: bool
    approved_at: datetime | None
    current: bool  # made from the draft's current values


class DraftTender(BaseModel):
    """The tender this draft made in the Tenders section."""

    id: uuid.UUID
    reference_no: str


class DraftRead(BaseModel):
    id: uuid.UUID
    template_key: str
    template_title: str
    status: DraftStatus
    revision: int
    input_text: str | None
    fields: dict[str, Any]  # {name: {value, source, quote?, confidence?}}
    questions: list[dict[str, str]]
    errors: dict[str, str]
    warnings: list[dict[str, str]]
    conflicts: list[dict[str, Any]]
    ready_to_generate: bool
    versions: list[VersionSummary]
    approved_version: int | None
    created_at: datetime
    updated_at: datetime
    tender: DraftTender | None = None  # in the Tenders section (made on the first Generate)
    tender_problem: str | None = None  # why it is not in Tenders yet


class VersionRead(BaseModel):
    number: int
    created_at: datetime
    draft_revision: int
    current: bool
    values: dict[str, Any]
    # per document: [{field, label, page | cell, text}]
    inserted: dict[str, list[dict[str, Any]]]
    checks: list[dict[str, Any]]
    previews: list[str]  # documents with a watermarked preview (dtp, notice)
    approved_at: datetime | None
    downloads: list[str]  # documents with a final file (after approval)


class HistoryItem(BaseModel):
    at: datetime
    by: str | None  # email
    by_name: str | None = None
    action: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None


class AiState(BaseModel):
    ai_on: bool  # off: the officer fills the form by hand; text and speech are not read


class TranscriptRead(BaseModel):
    text: str  # editable: the officer corrects it before the AI reads it
