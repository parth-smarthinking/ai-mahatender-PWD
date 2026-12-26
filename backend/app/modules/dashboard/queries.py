"""Numbers and lists for the overview screens. Reads only.

Every result is limited to the tenders the user may open, and every list to one page. The
queries count in the database, so a page costs the same with ten tenders or ten thousand.
Whether a result still stands is decided by evaluation, the order of prices by pricing.
"""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    ColumnElement,
    CompoundSelect,
    Integer,
    Numeric,
    Select,
    cast,
    func,
    literal,
    null,
    or_,
    select,
    union_all,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.criteria.template import available_templates, load_template
from app.models import (
    Bid,
    BidStatus,
    Company,
    Criterion,
    CriterionResult,
    Document,
    Tender,
    TenderChecklist,
    TenderStatus,
    User,
    UserRole,
)
from app.modules.dashboard.schemas import (
    AttentionItem,
    AttentionPage,
    BidCounts,
    BidOverview,
    BidPage,
    Lowest,
    RankingState,
    Summary,
    TenderOverview,
    TenderPage,
)
from app.modules.documents.upload import pending
from app.modules.evaluation.validity import needing_review
from app.modules.pricing.service import saved_ranking
from app.services.access import get_tender_for

CLOSED = (TenderStatus.EVALUATED, TenderStatus.AWARDED, TenderStatus.CANCELLED)
WAITING = (BidStatus.CLARIFICATION_REQUESTED, BidStatus.SHORTFALL)
# The officer can still decide these; the others are final or wait for the bidder
UNDECIDED = (BidStatus.SUBMITTED, BidStatus.UNDER_EVALUATION)
LOW_PRICE = "abnormally_low_below_estimate_pct"  # in domain/criteria_template_*.yaml


def _mine(user: User) -> ColumnElement[bool]:
    """The same rule as app/services/access.py, for many tenders at once."""
    if user.role is UserRole.ADMIN:
        return literal(True)
    return Tender.department_id == user.department_id


def _counts(user: User) -> Select[*tuple[Any, ...]]:
    """(tender id, bids by result), for every tender that has bids."""
    stale = needing_review().subquery()
    is_stale = stale.c.id.is_not(None)

    def number(condition: ColumnElement[bool]) -> ColumnElement[int]:
        return func.count(Bid.id).filter(condition)

    return (
        select(
            Bid.tender_id,
            func.count(Bid.id).label("total"),
            number((Bid.status == BidStatus.QUALIFIED) & ~is_stale).label("qualified"),
            number((Bid.status == BidStatus.DISQUALIFIED) & ~is_stale).label("disqualified"),
            number(is_stale).label("needs_review"),
            number(Bid.status.in_(WAITING)).label("waiting"),
            number(Bid.status.in_(UNDECIDED)).label("pending"),
        )
        .join(Tender, Tender.id == Bid.tender_id)
        .outerjoin(stale, stale.c.id == Bid.id)
        .where(_mine(user), Bid.status != BidStatus.WITHDRAWN)
        .group_by(Bid.tender_id)
    )


def _undecided() -> Select[*tuple[Any, ...]]:
    """(bid id, how many mandatory requirements wait for a decision), of the checklist that
    is in force. A bid that was not checked yet has none."""
    return (
        select(CriterionResult.bid_id, func.count().label("undecided"))
        .join(Criterion, Criterion.id == CriterionResult.criterion_id)
        .outerjoin(
            TenderChecklist,
            (TenderChecklist.tender_id == Criterion.tender_id)
            & TenderChecklist.superseded_at.is_(None),
        )
        .where(
            Criterion.checklist_id.is_not_distinct_from(TenderChecklist.id),
            Criterion.mandatory.is_(True),
            or_(
                CriterionResult.officer_status.is_(None),
                Criterion.checklist_id.is_not(None)
                & CriterionResult.system_changed_since_decision.is_(True),
            ),
        )
        .group_by(CriterionResult.bid_id)
    )


def _low_prices() -> ColumnElement[bool]:
    """Quoted more than the template's percentage below the estimate."""
    limits = []
    for category in available_templates():
        template = load_template(category)
        percent = template.defaults.get(LOW_PRICE) if template else None
        if percent is not None:
            most = Tender.estimated_cost * (1 - Decimal(str(percent)) / 100)
            limits.append((Tender.work_category == category) & (Bid.quoted_amount < most))
    return or_(*limits) if limits else literal(False)


def _attention(user: User) -> CompoundSelect[*tuple[Any, ...]]:
    """Everything that waits for the officer; `rank` puts the most pressing kind first."""
    undecided = _undecided().subquery()

    def one(rank: int, kind: str, number: Any, percent: Any) -> Select[*tuple[Any, ...]]:
        return (
            select(
                literal(rank).label("rank"),
                literal(kind).label("kind"),
                Tender.id.label("tender_id"),
                Tender.reference_no,
                Bid.id.label("bid_id"),
                Company.name.label("company"),
                number.label("undecided"),
                percent.label("percent_below"),
                Tender.created_at,
            )
            .select_from(Bid)
            .join(Tender, Tender.id == Bid.tender_id)
            .join(Company, Company.id == Bid.company_id)
            .where(_mine(user), Tender.status != TenderStatus.CANCELLED)
        )

    no_number, no_percent = cast(null(), Integer), cast(null(), Numeric)
    below = func.round((1 - Bid.quoted_amount / Tender.estimated_cost) * 100, 1)
    return union_all(
        one(1, "verify_again", no_number, no_percent).where(Bid.id.in_(needing_review())),
        one(2, "decide", undecided.c.undecided, no_percent)
        .join(undecided, undecided.c.bid_id == Bid.id)
        .where(Bid.status.in_(UNDECIDED)),
        one(3, "low_price", no_number, below).where(
            Bid.status == BidStatus.QUALIFIED, _low_prices()
        ),
    )


async def _number(session: AsyncSession, query: Any) -> int:
    return await session.scalar(select(func.count()).select_from(query.subquery())) or 0


async def summary(session: AsyncSession, user: User) -> Summary:
    tenders, active = (
        await session.execute(
            select(func.count(), func.count().filter(Tender.status.not_in(CLOSED)))
            .select_from(Tender)
            .where(_mine(user))
        )
    ).one()
    counts = _counts(user).where(Tender.status != TenderStatus.CANCELLED).subquery()
    row = (
        await session.execute(
            select(*(func.coalesce(func.sum(counts.c[k]), 0) for k in BidCounts.model_fields))
        )
    ).one()
    return Summary(
        tenders=tenders,
        active_tenders=active,
        bids=BidCounts(**{k: int(n) for k, n in zip(BidCounts.model_fields, row, strict=True)}),
        attention=await _number(session, _attention(user)),
    )


async def attention(session: AsyncSession, user: User, limit: int, offset: int) -> AttentionPage:
    items = _attention(user).subquery()
    rows = await session.execute(
        select(items)
        .order_by(items.c.rank, items.c.created_at.desc(), items.c.company, items.c.bid_id)
        .limit(limit)
        .offset(offset)
    )
    names = AttentionItem.model_fields
    return AttentionPage(
        items=[AttentionItem(**{k: row[k] for k in names}) for row in rows.mappings()],
        total=await _number(session, _attention(user)),
        limit=limit,
        offset=offset,
    )


async def tenders(
    session: AsyncSession,
    user: User,
    limit: int,
    offset: int,
    *,
    status: TenderStatus | None = None,
    region: str | None = None,
    search: str | None = None,
) -> TenderPage:
    """The newest tenders first, each with its bids by result and the state of its ranking."""
    chosen = select(Tender).where(_mine(user))
    if status is not None:
        chosen = chosen.where(Tender.status == status)
    if region is not None:
        chosen = chosen.where(Tender.region == region)
    if search and (words := search.strip()):
        chosen = chosen.where(
            or_(
                Tender.reference_no.icontains(words, autoescape=True),
                Tender.title.icontains(words, autoescape=True),
            )
        )
    page = list(
        await session.scalars(
            chosen.order_by(Tender.created_at.desc(), Tender.id).limit(limit).offset(offset)
        )
    )
    ids = [tender.id for tender in page]
    counted = await session.execute(_counts(user).where(Bid.tender_id.in_(ids)))
    counts = {
        row["tender_id"]: BidCounts(**{k: row[k] for k in BidCounts.model_fields})
        for row in counted.mappings()
    }
    items = []
    for tender in page:
        ranking = await saved_ranking(session, tender)  # no query if it is not ranked
        items.append(
            TenderOverview(
                id=tender.id,
                reference_no=tender.reference_no,
                title=tender.title,
                status=tender.status,
                estimated_cost=tender.estimated_cost,
                bid_submission_end=tender.bid_submission_end,
                region=tender.region,
                created_at=tender.created_at,
                bids=counts.get(tender.id, BidCounts()),
                ranking=RankingState(
                    at=ranking.at,
                    stale=ranking.stale,
                    lowest=[
                        Lowest(bid_id=r.bid_id, company=r.company, label=r.label, total=r.total)
                        for r in ranking.order
                        if r.rank == 1
                    ],
                )
                if ranking
                else None,
            )
        )
    return TenderPage(items=items, total=await _number(session, chosen), limit=limit, offset=offset)


async def bids(
    session: AsyncSession, user: User, tender_id: uuid.UUID, limit: int, offset: int
) -> BidPage:
    """The bids of one tender in the order they were added, with what is left to do."""
    tender = await get_tender_for(session, user, tender_id)
    chosen = select(Bid.id).where(Bid.tender_id == tender.id, Bid.status != BidStatus.WITHDRAWN)
    undecided = _undecided().subquery()
    files = (
        select(
            Document.bid_id,
            func.count().label("number"),
            func.count().filter(pending()).label("pending"),
        )
        .where(Document.tender_id == tender.id, Document.part_of.is_(None))
        .group_by(Document.bid_id)
        .subquery()
    )
    rows = await session.execute(
        select(
            Bid,
            Company.name,
            Bid.id.in_(needing_review()).label("stale"),
            func.coalesce(undecided.c.undecided, 0),
            func.coalesce(files.c.number, 0),
            func.coalesce(files.c.pending, 0),
        )
        .join(Company, Company.id == Bid.company_id)
        .outerjoin(undecided, undecided.c.bid_id == Bid.id)
        .outerjoin(files, files.c.bid_id == Bid.id)
        .where(Bid.id.in_(chosen))
        .order_by(Bid.created_at, Bid.id)
        .limit(limit)
        .offset(offset)
    )
    return BidPage(
        items=[
            BidOverview(
                id=bid.id,
                company=company,
                official_bid_id=bid.official_bid_id,
                status=bid.status,
                needs_review=stale,
                undecided=open_ones,
                documents=number,
                documents_pending=waiting,
                quoted_amount=bid.quoted_amount,
            )
            for bid, company, stale, open_ones, number, waiting in rows
        ],
        total=await _number(session, chosen),
        limit=limit,
        offset=offset,
    )
