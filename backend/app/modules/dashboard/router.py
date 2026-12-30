"""Overviews for the officer's screens: one request instead of one per tender.

GET /api/v1/dashboard/summary                     totals
GET /api/v1/dashboard/attention                   what waits for the officer, by page
GET /api/v1/dashboard/tenders                     tenders with their bids by result, by page
GET /api/v1/dashboard/tenders/{id}                one tender, as in that list
GET /api/v1/dashboard/tenders/{id}/bids           one tender's bids and what is left, by page
GET /api/v1/dashboard/pipeline                    how many tenders are at each stage
GET /api/v1/dashboard/dates                       the coming dates
GET /api/v1/dashboard/activity                    what was done lately
GET /api/v1/dashboard/prices                      the price evaluation, by page
GET /api/v1/dashboard/reports                     the figures of a financial year

Limited to the user's department, like every other list. An empty list means that there is
nothing; if the database can't be reached the answer is 503, never an empty list.
"""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.core.db import SessionDep
from app.models import TenderSource, TenderStatus
from app.modules.dashboard import home, prices, queries, reports
from app.modules.dashboard.schemas import (
    ActivityList,
    AttentionPage,
    BidPage,
    DateList,
    Pipeline,
    PriceStage,
    PriceTenderPage,
    ReportFigures,
    Summary,
    TenderOverview,
    TenderPage,
    TenderStage,
    TenderState,
)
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
    """Bids to verify again first, then bids with open decisions, then unusually low prices,
    priced BOQs still to upload, and letters whose email failed."""
    return await queries.attention(session, user, limit, offset)


@router.get("/tenders", response_model=TenderPage)
async def dashboard_tenders(
    session: SessionDep,
    user: Staff,
    limit: Limit = 20,
    offset: Offset = 0,
    status: TenderStatus | None = None,
    state: TenderState | None = None,
    stage: TenderStage | None = None,
    source: TenderSource | None = None,
    region: Annotated[str | None, Query(max_length=40)] = None,
    created_from: date | None = None,
    created_to: date | None = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
    sort: Literal["created", "bid_end"] = "created",
) -> TenderPage:
    """The newest first, or by the closing date. `search` looks in the reference and the name of
    work. `state` is the word shown for a tender, `status` the value stored with it."""
    return await queries.tenders(
        session,
        user,
        limit,
        offset,
        status=status,
        state=state,
        stage=stage,
        source=source,
        region=region,
        created_from=created_from,
        created_to=created_to,
        search=search,
        sort=sort,
    )


@router.get("/tenders/{tender_id}", response_model=TenderOverview)
async def dashboard_tender(
    tender_id: uuid.UUID, session: SessionDep, user: Staff
) -> TenderOverview:
    return await queries.tender(session, user, tender_id)


@router.get("/tenders/{tender_id}/bids", response_model=BidPage)
async def dashboard_bids(
    tender_id: uuid.UUID, session: SessionDep, user: Staff, limit: Limit = 50, offset: Offset = 0
) -> BidPage:
    return await queries.bids(session, user, tender_id, limit, offset)


@router.get("/pipeline", response_model=Pipeline)
async def dashboard_pipeline(
    session: SessionDep, user: Staff, newest: Annotated[int, Query(ge=0, le=10)] = 2
) -> Pipeline:
    """Every stage in order, each with its `newest` tenders (or drafts)."""
    return await home.pipeline(session, user, newest)


@router.get("/dates", response_model=DateList)
async def dashboard_dates(
    session: SessionDep, user: Staff, days: Annotated[int, Query(ge=1, le=90)] = 21
) -> DateList:
    """From today until `days` days from now, the nearest first. At most 50."""
    return await home.important_dates(session, user, days)


@router.get("/activity", response_model=ActivityList)
async def dashboard_activity(
    session: SessionDep,
    user: Staff,
    limit: Annotated[int, Query(ge=1, le=20)] = 4,
    mine_today: bool = False,
) -> ActivityList:
    """The latest first. `mine_today`: only what the user finished today (in India)."""
    return await home.activity(session, user, limit, mine_today)


@router.get("/prices", response_model=PriceTenderPage)
async def dashboard_prices(
    session: SessionDep,
    user: Staff,
    limit: Limit = 20,
    offset: Offset = 0,
    stage: PriceStage | None = None,
    region: Annotated[str | None, Query(max_length=40)] = None,
    created_from: date | None = None,
    created_to: date | None = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
) -> PriceTenderPage:
    """Prices opened first, then technical results, then awarded; the latest closing date
    first. `region=none`: not set. `search` also looks in the bidders' names."""
    return await prices.tenders(
        session,
        user,
        limit,
        offset,
        stage=stage,
        region=region,
        created_from=created_from,
        created_to=created_to,
        search=search,
    )


@router.get("/reports", response_model=ReportFigures)
async def dashboard_reports(
    session: SessionDep, user: Staff, year: Annotated[int | None, Query(ge=2000, le=2100)] = None
) -> ReportFigures:
    """`year` is when the financial year begins (2026 = 2026-27). Without it: the present one."""
    return await reports.figures(session, user, year)
