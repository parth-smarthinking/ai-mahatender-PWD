"""Overviews for the officer's screens: one request instead of one per tender.

GET /api/v1/dashboard/summary                     totals
GET /api/v1/dashboard/attention                   what waits for the officer, by page
GET /api/v1/dashboard/tenders                     tenders with their bids by result, by page
GET /api/v1/dashboard/tenders/{id}/bids           one tender's bids and what is left, by page

Limited to the user's department, like every other list. An empty list means that there is
nothing; if the database can't be reached the answer is 503, never an empty list.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.db import SessionDep
from app.models import TenderStatus
from app.modules.dashboard import queries
from app.modules.dashboard.schemas import AttentionPage, BidPage, Summary, TenderPage
from app.modules.identity.dependencies import Staff

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

Limit = Annotated[int, Query(ge=1, le=50)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]


@router.get("/summary", response_model=Summary)
async def dashboard_summary(session: SessionDep, user: Staff) -> Summary:
    return await queries.summary(session, user)


@router.get("/attention", response_model=AttentionPage)
async def dashboard_attention(
    session: SessionDep, user: Staff, limit: Limit = 20, offset: Offset = 0
) -> AttentionPage:
    """Bids to verify again first, then bids with open decisions, then unusually low prices."""
    return await queries.attention(session, user, limit, offset)


@router.get("/tenders", response_model=TenderPage)
async def dashboard_tenders(
    session: SessionDep,
    user: Staff,
    limit: Limit = 20,
    offset: Offset = 0,
    status: TenderStatus | None = None,
    region: Annotated[str | None, Query(max_length=40)] = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
) -> TenderPage:
    """The newest first. `search` looks in the reference and the name of work."""
    return await queries.tenders(
        session, user, limit, offset, status=status, region=region, search=search
    )


@router.get("/tenders/{tender_id}/bids", response_model=BidPage)
async def dashboard_bids(
    tender_id: uuid.UUID, session: SessionDep, user: Staff, limit: Limit = 50, offset: Offset = 0
) -> BidPage:
    return await queries.bids(session, user, tender_id, limit, offset)
