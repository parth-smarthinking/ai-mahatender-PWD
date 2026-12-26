"""API shapes for tender criteria."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import AwareDatetime, BaseModel, Field

from app.models import CriterionMethod
from app.schemas.text import PossibleYear


class ClauseReference(BaseModel):
    document_id: uuid.UUID
    page: int = Field(ge=1)
    reference: str = Field(min_length=1, max_length=200)


class ChecklistRead(BaseModel):
    id: uuid.UUID
    version: int
    sources: list[dict[str, Any]]
    sources_current: bool = True


class ChecklistVersion(BaseModel):
    version: int
    confirmed_at: datetime
    confirmed_by: str | None  # None: the user was removed
    sources: list[str]  # the tender papers it was made from
    in_force: bool


class ConfirmChecklist(BaseModel):
    bid_submission_end: Annotated[AwareDatetime, PossibleYear] | None = None


class CriterionRead(BaseModel):
    id: uuid.UUID
    code: str
    title: str
    check: str | None
    method: CriterionMethod
    params: dict[str, Any]
    evidence_doc_types: list[str]
    rule_text: str | None
    source: str  # "template" | "manual" | "nit_ai"
    needs_verification: bool
    # Read from the NIT: {document_id, page, quote, confidence, from_nit, from_template}
    nit_evidence: dict[str, Any] | None
    clause: ClauseReference | None
    mandatory: bool
    sort_order: int
    # Calculated for this tender right now, e.g. {"min_average_turnover_inr": "6727250.00"}.
    thresholds: dict[str, Any]
    warnings: list[str]


class CriterionCreate(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,19}$")
    title: str = Field(min_length=3, max_length=500)
    # Leave empty for a custom criterion the officer judges by hand.
    check: str | None = None
    method: CriterionMethod | None = None  # default: "manual" without a check, else "rule"
    params: dict[str, Any] = Field(default_factory=dict)
    evidence_doc_types: list[str] = Field(default_factory=list)
    rule_text: str | None = Field(default=None, max_length=4000)
    clause: ClauseReference | None = None
    mandatory: bool = True


class CriterionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=500)
    params: dict[str, Any] | None = None
    evidence_doc_types: list[str] | None = None
    rule_text: str | None = Field(default=None, max_length=4000)
    clause: ClauseReference | None = None
    mandatory: bool | None = None


class NitReadStarted(BaseModel):
    job_id: uuid.UUID  # poll GET /api/v1/jobs/{job_id}; its result lists what was found
    nit_document_id: uuid.UUID


class Suggestion(BaseModel):
    """One requirement the AI found in the tender papers, and where."""

    key: str
    kind: str  # a check in app/criteria/checks.py, or "other"
    title: str
    params: dict[str, Any]
    document_type: str | None
    conditional: bool
    area: str = ""
    listed: bool = True  # in the tender's own list, not only in general conditions
    document_id: uuid.UUID
    filename: str
    page: int
    quote: str
    quote_checked: bool
    also: list[dict[str, Any]]
    added: bool
    unclear: bool = False  # two different values: the officer says which one is right


class RequirementsRead(BaseModel):
    """The AI's reading of the tender papers. The clear suggestions are ticked by the
    system; the others wait for the officer."""

    ai_on: bool
    has_files: bool
    job_id: uuid.UUID | None = None
    status: str | None = None
    running: bool = False
    progress: int = 0
    error: str | None = None
    current: bool = True  # False: the tender files changed after the reading
    ticked: bool = False  # the clear suggestions were put on the checklist already
    suggestions: list[Suggestion] = Field(default_factory=list)
    set_aside: list[dict[str, Any]] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    not_required: list[dict[str, Any]] = Field(default_factory=list)
    unread: list[str] = Field(default_factory=list)
    documents: list[dict[str, Any]] = Field(default_factory=list)
    boq: list[dict[str, Any]] = Field(default_factory=list)
    # Read from the papers by code: {closing, works, yearly, exemption,
    # tender_fee, earnest_money: each with its page and words; days, months, yearly_value}
    # (app/modules/checklists/paper_values.py)
    papers: dict[str, Any] = Field(default_factory=dict)


class PickSuggestions(BaseModel):
    job_id: uuid.UUID
    keys: list[str] = Field(min_length=1, max_length=300)


class TemplateInfo(BaseModel):
    work_category: str
    version: str
    criteria: list[str]  # "C1 Valid Electrical Contractor Licence", ...
