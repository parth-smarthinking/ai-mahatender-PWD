"""Price evaluation: the tenders whose bids are being compared, a page at a time.

Reads only, limited to the user's department as in queries.py. A tender is here once its
technical evaluation has begun; before that there is no bid to compare.
"""

from collections.abc import Mapping
from datetime import date, datetime, timedelta
from typing import Any, get_args

from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Bid, BidStatus, Company, Tender, User
from app.modules.dashboard.queries import _counts, of_department, stage_of
from app.modules.dashboard.schemas import (
    LowestPrice,
    PriceStage,
    PriceTender,
    PriceTenderPage,
)
from app.modules.pricing.service import boq_uploaded, saved_ranking
from app.modules.tenders.facts import IST

ORDER: dict[Any, int] = {"prices": 1, "technical": 2, "awarded": 3}  # what is to be done first
NO_REGION = "none"


def _begins(day: date) -> datetime:
    return datetime.combine(day, datetime.min.time(), IST)


def _found(word: str) -> Any:
    """In a query on tenders: is the word in the reference, the name of work or a firm's name?"""
    bidder = (
        select(Bid.id)
        .join(Company, Company.id == Bid.company_id)
        .where(
            Bid.tender_id == Tender.id,
            Bid.status != BidStatus.WITHDRAWN,
            Company.name.icontains(word, autoescape=True),
        )
        .correlate(Tender)
        .exists()
    )
    return or_(
        Tender.reference_no.icontains(word, autoescape=True),
        Tender.title.icontains(word, autoescape=True),
        bidder,
    )


async def tenders(
    session: AsyncSession,
    user: User,
    limit: int,
    offset: int,
    *,
    stage: PriceStage | None = None,
    region: str | None = None,
    created_from: date | None = None,
    created_to: date | None = None,
    search: str | None = None,
) -> PriceTenderPage:
    """By stage, then the latest closing date first."""
    where = stage_of()
    chosen = select(Tender, where.label("stage")).where(
        of_department(user, Tender),
        where == stage if stage else where.in_(get_args(PriceStage)),
    )
    if region is not None:
        chosen = chosen.where(
            Tender.region.is_(None) if region == NO_REGION else Tender.region == region
        )
    if created_from is not None:
        chosen = chosen.where(Tender.created_at >= _begins(created_from))
    if created_to is not None:
        chosen = chosen.where(Tender.created_at < _begins(created_to) + timedelta(days=1))
    for word in (search or "").split()[:10]:
        chosen = chosen.where(_found(word))

    page = (
        await session.execute(
            chosen.order_by(
                case(ORDER, value=where),
                Tender.bid_submission_end.desc().nulls_last(),
                Tender.created_at.desc(),
                Tender.id,
            )
            .limit(limit)
            .offset(offset)
        )
    ).all()
    ids = [tender.id for tender, _ in page]
    counted = await session.execute(
        _counts(user)
        .add_columns(
            func.count(Bid.id)
            .filter(Bid.status == BidStatus.QUALIFIED, boq_uploaded())
            .label("boqs")
        )
        .where(Bid.tender_id.in_(ids))
    )
    counts = {row["tender_id"]: row for row in counted.mappings()}
    items = []
    for tender, at in page:
        row: Mapping[Any, Any] = counts.get(tender.id, {})
        ranking = await saved_ranking(session, tender)  # no query if it is not ranked
        items.append(
            PriceTender(
                id=tender.id,
                reference_no=tender.reference_no,
                title=tender.title,
                estimated_cost=tender.estimated_cost,
                stage=at,
                bidders=row.get("total", 0),
                qualified=row.get("qualified", 0),
                undecided=sum(row.get(k, 0) for k in ("needs_review", "waiting", "pending")),
                boqs=row.get("boqs", 0),
                stale=ranking.stale if ranking else False,
                lowest=[
                    LowestPrice(
                        company=r.company,
                        total=r.total,
                        percent=r.percent,
                        unusually_low=r.unusually_low,
                    )
                    for r in (ranking.order if ranking else [])
                    if r.rank == 1
                ],
            )
        )
    total = await session.scalar(select(func.count()).select_from(chosen.subquery()))
    return PriceTenderPage(items=items, total=total or 0, limit=limit, offset=offset)
