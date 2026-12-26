"""API shapes for a bidder's own pre-check."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class BidderTender(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reference_no: str
    title: str
    work_category: str
    estimated_cost: Decimal
    emd_amount: Decimal | None
    bid_submission_end: datetime | None
    completion_months: int | None


class BidderCriterion(BaseModel):
    code: str
    title: str
    thresholds: dict[str, Any]
    documents_needed: list[str]


class BidderTenderDetail(BidderTender):
    criteria: list[BidderCriterion]
    criteria_source: str  # "tender" (set by the officer) or "template" (standard rules)


class PrecheckRead(BaseModel):
    id: uuid.UUID
    tender_id: uuid.UUID
    tender_reference: str
    checked_at: datetime | None
    result: dict[str, Any]
    files: list[dict[str, Any]]
