"""The figures of the Reports page for one financial year (1 April to 31 March, in India).

Reads only, counted in the database, limited to the user's department as in queries.py. Only
what an officer decided counts as qualified or disqualified. A price counts while the
technical results it was ranked from are all final and stand; otherwise it is to be ranked
again. A tender belongs to the year in which it was added.
"""

import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, case, func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Bid,
    BidStatus,
    Company,
    Criterion,
    CriterionResult,
    Document,
    ResultStatus,
    Tender,
    TenderChecklist,
    TenderStatus,
    User,
)
from app.modules.dashboard.prices import ORDER
from app.modules.dashboard.queries import _counts, of_department, stage_of
from app.modules.dashboard.schemas import (
    ReportBids,
    ReportFigures,
    ReportPrice,
    ReportReason,
    ReportTender,
)
from app.modules.pricing.limits import low_percent, percent_of, unusually_low
from app.modules.pricing.service import bids_ranked, lowest_total, ranked_bidders
from app.modules.pricing.sheet import items_of, ranked_of, state
from app.modules.tenders.facts import IST

MOST_REASONS = 10
MOST_TENDERS = 50


def financial_year(at: datetime) -> int:
    """2026 for the year 2026-27."""
    day = at.astimezone(IST)
    return day.year if day.month >= 4 else day.year - 1


def _in(year: int) -> list[ColumnElement[bool]]:
    return [
        Tender.created_at >= datetime(year, 4, 1, tzinfo=IST),
        Tender.created_at < datetime(year + 1, 4, 1, tzinfo=IST),
    ]


async def _years(session: AsyncSession, user: User) -> list[int]:
    """The years that have a tender, and the present one; the latest first."""
    local = func.timezone("Asia/Kolkata", Tender.created_at)
    begins = func.date_part("year", local - literal_column("interval '3 months'"))
    found = await session.scalars(select(begins).where(of_department(user, Tender)).distinct())
    return sorted({*(int(year) for year in found), financial_year(datetime.now(UTC))}, reverse=True)


async def _names(
    session: AsyncSession, bid_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, tuple[str, BidStatus]]:
    rows = await session.execute(
        select(Bid.id, Company.name, Bid.status)
        .join(Company, Company.id == Bid.company_id)
        .where(Bid.id.in_(list(bid_ids)))
    )
    return {bid_id: (name, status) for bid_id, name, status in rows}


async def figures(session: AsyncSession, user: User, year: int | None) -> ReportFigures:
    if year is None:
        year = financial_year(datetime.now(UTC))
    chosen = [of_department(user, Tender), Tender.status != TenderStatus.CANCELLED, *_in(year)]
    counts = _counts(user).where(*chosen[1:]).subquery()
    c = counts.c
    checked = c.total - c.so_far_unchecked
    undecided = c.needs_review + c.waiting + c.pending
    stands = bids_ranked() & (undecided == 0) & (c.qualified == ranked_bidders())

    tenders = await session.scalar(select(func.count()).select_from(Tender).where(*chosen))
    row = (
        await session.execute(
            select(
                func.count().filter(checked > 0),
                func.coalesce(func.sum(checked), 0),
                func.coalesce(func.sum(c.qualified), 0),
                func.sum(Tender.estimated_cost).filter(stands),
                func.sum(case((stands, lowest_total()))),
            )
            .select_from(counts)
            .join(Tender, Tender.id == c.tender_id)
        )
    ).one()
    with_results, bidders, qualified, estimate, lowest = row

    read = await session.scalar(
        select(func.count())
        .select_from(Document)
        .join(Bid, Bid.id == Document.bid_id)
        .join(Tender, Tender.id == Bid.tender_id)
        .where(
            *chosen,
            Bid.status != BidStatus.WITHDRAWN,
            Document.extracted.has_key("fields"),  # its values were read
        )
    )
    reasons = await session.execute(
        select(Criterion.title, func.count(CriterionResult.bid_id.distinct()).label("bidders"))
        .select_from(CriterionResult)
        .join(Criterion, Criterion.id == CriterionResult.criterion_id)
        .join(Bid, Bid.id == CriterionResult.bid_id)
        .join(Tender, Tender.id == Bid.tender_id)
        .outerjoin(
            TenderChecklist,
            (TenderChecklist.tender_id == Tender.id) & TenderChecklist.superseded_at.is_(None),
        )
        .where(
            *chosen,
            Criterion.checklist_id.is_not_distinct_from(TenderChecklist.id),  # the one in force
            Criterion.mandatory.is_(True),
            Bid.status.not_in((BidStatus.WITHDRAWN, BidStatus.QUALIFIED)),
            func.coalesce(CriterionResult.officer_status, CriterionResult.system_status).in_(
                (ResultStatus.NOT_MET, ResultStatus.UNCLEAR)
            ),
        )
        .group_by(Criterion.title)
        .order_by(func.count(CriterionResult.bid_id.distinct()).desc(), Criterion.title)
        .limit(MOST_REASONS)
    )

    where = func.coalesce(stage_of(), "technical")
    rows = (
        await session.execute(
            select(Tender, where.label("stage"), counts, stands.label("stands"))
            .join(counts, c.tender_id == Tender.id)
            .where(checked > 0)
            .order_by(
                case(ORDER, value=where),
                Tender.bid_submission_end.desc().nulls_last(),
                Tender.created_at.desc(),
                Tender.id,
            )
            .limit(MOST_TENDERS)
        )
    ).all()
    orders = {r.Tender.id: ranked_of(state(r.Tender.details)) for r in rows if r.stands}
    names = await _names(session, (uuid.UUID(o.bid_id) for order in orders.values() for o in order))
    items = []
    for r in rows:
        tender = r.Tender
        limit = low_percent(tender.work_category)
        items.append(
            ReportTender(
                id=tender.id,
                reference_no=tender.reference_no,
                title=tender.title,
                stage=r.stage,
                bids=_bids_of(r),
                final=r.needs_review + r.waiting + r.pending == 0,
                prices=[
                    ReportPrice(
                        company=names[uuid.UUID(o.bid_id)][0],
                        label=o.label,
                        total=o.total,
                        percent=percent_of(o.total, tender.estimated_cost),
                        unusually_low=unusually_low(o.total, tender.estimated_cost, limit),
                    )
                    for o in orders.get(tender.id, [])
                    if uuid.UUID(o.bid_id) in names
                ],
                boq_items=sum(i.qty is not None for i in items_of(state(tender.details))),
                low_percent=limit,
            )
        )
    return ReportFigures(
        year=year,
        years=await _years(session, user),
        tenders=tenders or 0,
        with_results=with_results,
        bidders_checked=int(bidders),
        documents_read=read or 0,
        qualified=int(qualified),
        below_estimate=None if estimate is None else estimate - lowest,
        percent=None if estimate is None else percent_of(lowest, estimate),
        reasons=[ReportReason(title=title, bidders=number) for title, number in reasons],
        items=items,
    )


def _bids_of(row: Any) -> ReportBids:
    """`clarification`: asked for, or an answer is unclear or to be verified again."""
    return ReportBids(
        total=row.total,
        qualified=row.qualified,
        clarification=row.so_far_to_check,
        disqualified=row.disqualified,
        pending=row.total - row.qualified - row.so_far_to_check - row.disqualified,
    )
