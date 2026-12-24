"""API shapes for the live checklist shown while a bidder's files are processed."""

import uuid
from typing import Literal

from pydantic import BaseModel

StepState = Literal["waiting", "running", "done", "failed"]


class FoundKind(BaseModel):
    doc_type: str
    page: int  # the first page it was seen on


class DocumentProgress(BaseModel):
    """One document whose details the AI reads."""

    id: uuid.UUID
    doc_type: str | None
    page: int | None  # its first page, for a document inside a merged PDF
    state: StepState


class FileProgress(BaseModel):
    """One uploaded file: opened, then searched for its documents, then each one is read."""

    id: uuid.UUID
    filename: str
    pages: int | None
    opened: StepState
    finding: StepState | None  # None: not needed, the officer gave the type (or the AI is off)
    pages_read: int
    found: list[FoundKind]  # so far
    documents: list[DocumentProgress]
    percent: int  # how much of the work on this file is done, counted in pages


class RequirementProgress(BaseModel):
    id: uuid.UUID
    title: str
    state: StepState


class BidProgress(BaseModel):
    running: bool
    files: list[FileProgress]
    # The tender's checklist while the AI compares this bidder with it; [] otherwise
    requirements: list[RequirementProgress]
