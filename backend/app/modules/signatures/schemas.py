"""API shapes for the signatures found in a bidder's files."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models import SignatureStatus, SignerSide


class LooksLike(BaseModel):
    """The decided signature that this one looks like."""

    id: uuid.UUID
    page: int
    status: SignatureStatus
    alike: float = Field(ge=0, le=1)


class SimilarOne(BaseModel):
    """Another one in review that the officer can decide together with this one."""

    id: uuid.UUID
    page: int
    alike: float = Field(ge=0, le=1)


class SignatureRead(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    page: int
    box: list[float]  # left, top, right, bottom: shares (0-1) of the page
    label: str
    side: SignerSide
    status: SignatureStatus
    by_officer: bool  # decided by an officer, not because it looks like another one
    decided_at: datetime | None
    decided_by: str | None = None  # the name of the officer who decided it
    like: LooksLike | None
    would_pass: int = 0  # in review: how many others would pass if this one is approved
    similar: list[SimilarOne] = []


class SignatureList(BaseModel):
    state: Literal["none", "running", "failed", "done"]  # of the search
    percent: int = 0
    signatures: list[SignatureRead]


class SignatureDecision(BaseModel):
    status: Literal["approved", "rejected", "not_signature", "review"]
    also: list[uuid.UUID] = Field(default=[], max_length=60)  # ticked: decided the same way
    side: SignerSide | None = None  # whose signature it is; None: as it was
