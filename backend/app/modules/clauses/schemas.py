"""API shapes for the standard clauses of a division's DTP."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ClauseRead(BaseModel):
    id: uuid.UUID
    division: str
    format: str
    section: str
    sort_order: int
    title: str
    text: str
    locked: bool
    match_all: bool
    active: bool
    labels: list[str]  # kinds of work it is for; none: every work
    blanks: list[str]  # the values it prints
    updated_at: datetime


class ClauseCreate(BaseModel):
    division: str = Field(max_length=60)
    format: str = Field(max_length=20)
    section: str = Field(max_length=60)
    sort_order: int | None = Field(default=None, ge=0, le=1_000_000)  # default: last
    title: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=1, max_length=60_000)
    locked: bool = False
    match_all: bool = False
    active: bool = True
    labels: list[str] = Field(default_factory=list, max_length=20)


class ClauseUpdate(BaseModel):
    """Only what is given changes."""

    section: str | None = Field(default=None, max_length=60)
    sort_order: int | None = Field(default=None, ge=0, le=1_000_000)
    title: str | None = Field(default=None, min_length=1, max_length=300)
    text: str | None = Field(default=None, min_length=1, max_length=60_000)
    locked: bool | None = None
    match_all: bool | None = None
    active: bool | None = None
    labels: list[str] | None = Field(default=None, max_length=20)


class ClauseHistoryItem(BaseModel):
    at: datetime
    by: str | None  # email
    action: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None


class PreviewRequest(BaseModel):
    division: str = Field(max_length=60)
    format: str = Field(max_length=20)
    work_types: list[str] = Field(min_length=1, max_length=12)
