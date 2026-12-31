"""API shapes for creating a tender from a template."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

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
    options: list[dict[str, str]] | None = None  # a drop-down: [{value, label}]
    widget: str | None = None  # "meeting": applicable or not, then date, time and place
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


class FormatOption(BaseModel):
    key: str
    title: str
    sections: list[str]  # where a clause can stand, in printing order


class OfficeOption(BaseModel):
    key: str
    name: str
    format: str


class WorkTypeOption(BaseModel):
    key: str
    title: str
    manpower: bool
    sub_work: bool  # False: only says how the others are done; at least one other is needed


class SetupOption(BaseModel):
    """What can be picked for one division at the start of a draft."""

    division: str
    title: str
    yours: bool  # the officer's own division
    formats: list[FormatOption]
    offices: list[OfficeOption]
    work_types: list[WorkTypeOption]


class DraftCreate(BaseModel):
    """Either a setup (division, office, kinds of work) or the key of an old format."""

    template_key: str | None = None
    division: str | None = Field(default=None, max_length=60)
    dtp_format: str | None = Field(default=None, max_length=20)  # default: the office's own
    office: str | None = Field(default=None, max_length=60)
    work_types: list[str] = Field(default_factory=list, max_length=12)
    text: str | None = Field(default=None, max_length=20000)
    department_id: uuid.UUID | None = None  # admins only; officers use their own

    @model_validator(mode="after")
    def _one_kind(self) -> "DraftCreate":
        setup = (self.division, self.office, self.work_types)
        if self.template_key:
            if any(setup):
                raise ValueError("give either template_key or division, office and work_types")
        elif not all(setup):
            raise ValueError("give division, office and at least one of work_types")
        return self


class SetupUpdate(BaseModel):
    revision: int
    office: str | None = Field(default=None, max_length=60)
    work_types: list[str] | None = Field(default=None, min_length=1, max_length=12)


class ReadText(BaseModel):
    text: str = Field(min_length=3, max_length=20000)


class FieldsUpdate(BaseModel):
    # text for most fields; a list of rows for "requirements" and an old draft's "items"; with a
    # setup, "items" is {kind of work: rows} (see documents/items.py)
    values: dict[str, str | list[dict[str, Any]] | dict[str, list[dict[str, Any]]] | None]
    revision: int  # the draft revision you edited; a newer one means someone else changed it


class Approve(BaseModel):
    confirm: bool  # "I have reviewed the three documents and approve them"
    accept_changes: bool = False  # "The changes made in the Word files are intended"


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


class SetupRead(BaseModel):
    division: str
    division_title: str
    dtp_format: str
    office: str
    office_name: str
    work_types: list[str]  # their keys, in the order picked


class CalculatedRead(BaseModel):
    value: str | None
    rule: str  # in words, for the officer
    overridden: bool  # the value is the officer's, not the rule's


class SubWorkRead(BaseModel):
    work_type: str
    title: str
    items_count: int
    subtotal: str | None  # None while a row is not complete


class ClausePreview(BaseModel):
    section: str
    title: str
    labels: list[str]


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
    # Only for a draft with a setup:
    setup: SetupRead | None = None
    form_fields: list[TemplateField] = Field(default_factory=list)
    steps: list[TemplateStep] = Field(default_factory=list)
    calculated: dict[str, CalculatedRead] = Field(default_factory=dict)
    sub_works: list[SubWorkRead] = Field(default_factory=list)
    requirements: list[dict[str, Any]] = Field(default_factory=list)
    clauses_preview: list[ClausePreview] = Field(default_factory=list)  # not in the list of drafts
    dropped_fields: list[str] = Field(default_factory=list)  # after a change of setup


class WordChange(BaseModel):
    """One paragraph that is not as it was generated."""

    document: str
    before: str  # empty: added
    after: str  # empty: removed
    locked: bool  # standard legal text
    values: list[str]  # facts of the tender that are no longer there, e.g. ["emd"]


class WordRead(BaseModel):
    """The Word files of a version, which may be changed until it is approved."""

    documents: list[str]
    editable: bool
    edited: bool  # saved in the editor at least once
    saved_at: datetime | None
    pdf_ready: bool  # the PDFs are of the Word files as they are now
    changes: list[WordChange]  # when the PDFs were made


class EditorRead(BaseModel):
    """Where to show the Word editor. The key is posted to `url`, never put in an address."""

    url: str
    access_token: str
    access_token_ttl: int  # when it ends, in milliseconds since 1970, as the editor wants it


class VersionRead(BaseModel):
    number: int
    created_at: datetime
    draft_revision: int
    current: bool
    values: dict[str, Any]
    # per document: [{field, label, page | cell, text}]
    inserted: dict[str, list[dict[str, Any]]]
    checks: list[dict[str, Any]]  # {document, check, ok, detail, level, page, line}
    previews: list[str]  # documents with a watermarked preview (dtp, notice)
    approved_at: datetime | None
    downloads: list[str]  # documents with a final file (after approval)
    files: dict[str, list[str]] = Field(default_factory=dict)  # their kinds: {"dtp": ["docx", ..]}
    word: WordRead | None = None  # None: made without the editing step


class UploadChecks(BaseModel):
    ok: bool
    checks: list[dict[str, Any]]


class ItemsNote(BaseModel):
    kind: str  # see documents/items_excel.py
    item: int | None  # the row of the table it is about; None: not taken
    text: str


class ItemsFileRead(BaseModel):
    """Schedule B read from an Excel file: not saved, the officer checks it first."""

    rows: list[dict[str, str | None]]
    notes: list[ItemsNote]
    total: str
    file_total: str | None  # the total printed in the file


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
