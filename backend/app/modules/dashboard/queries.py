"""Numbers and lists for the overview screens. Reads only.

Every result is limited to the tenders the user may open, and every list to one page. The
queries count in the database, so a page costs the same with ten tenders or ten thousand.
Whether a result still stands is decided by evaluation, the order of prices by pricing.
"""

import uuid
from datetime import date, datetime, time, timedelta
from typing import Any, Literal
from typing import cast as cast_type

from sqlalchemy import (
    ARRAY,
    ColumnElement,
    CompoundSelect,
    DateTime,
    Integer,
    Numeric,
    Select,
    String,
    Uuid,
    case,
    cast,
    func,
    literal,
    null,
    or_,
    select,
    union_all,
)
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.criteria.template import available_templates
from app.models import (
    Bid,
    BidShortfall,
    BidStatus,
    Company,
    Criterion,
    CriterionResult,
    Document,
    DraftStatus,
    EmailStatus,
    ResultStatus,
    Tender,
    TenderChecklist,
    TenderDraft,
    TenderSource,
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
    BidsSoFar,
    Lowest,
    RankingState,
    Summary,
    TenderOverview,
    TenderPage,
    TenderStage,
    TenderState,
)
from app.modules.documents.upload import pending
from app.modules.evaluation.validity import FINAL_BID_STATUSES, needing_review
from app.modules.pricing.limits import low_percent
from app.modules.pricing.service import (
    bids_ranked,
    boq_uploaded,
    prices_opened,
    saved_ranking,
)
from app.modules.tenders.facts import IST
from app.services.access import get_tender_for

CLOSED = (TenderStatus.EVALUATED, TenderStatus.AWARDED, TenderStatus.CANCELLED)
WAITING = (BidStatus.CLARIFICATION_REQUESTED, BidStatus.SHORTFALL)
# The officer can still decide these; the others are final or wait for the bidder
UNDECIDED = (BidStatus.SUBMITTED, BidStatus.UNDER_EVALUATION)


def of_department(user: User, owner: type[Tender] | type[TenderDraft]) -> ColumnElement[bool]:
    """The same rule as app/services/access.py, for many tenders or drafts at once."""
    if user.role is UserRole.ADMIN:
        return literal(True)
    return owner.department_id == user.department_id


def _mine(user: User) -> ColumnElement[bool]:
    return of_department(user, Tender)


def being_drafted() -> ColumnElement[bool]:
    """In a query on tenders: is it still being prepared? Its draft is not approved."""
    return (
        select(TenderDraft.id)
        .where(TenderDraft.id == Tender.draft_id, TenderDraft.status != DraftStatus.APPROVED)
        .correlate(Tender)
        .exists()
    )


def _unfinished() -> Select[uuid.UUID]:
    """The tenders with a bid that has no result, or one that no longer stands."""
    other = aliased(Bid)
    return select(other.tender_id).where(
        or_(
            other.status.not_in((*FINAL_BID_STATUSES, BidStatus.WITHDRAWN)),
            other.id.in_(needing_review()),
        )
    )


def _has_bids() -> ColumnElement[bool]:
    return (
        select(Bid.id)
        .where(Bid.tender_id == Tender.id, Bid.status != BidStatus.WITHDRAWN)
        .correlate(Tender)
        .exists()
    )


def state_of() -> ColumnElement[str]:
    """In a query on tenders: the word shown for the tender (TenderState)."""
    return case(
        (Tender.status == TenderStatus.CANCELLED, "cancelled"),
        (Tender.status == TenderStatus.AWARDED, "awarded"),
        (being_drafted(), "draft"),
        (_has_bids() & Tender.id.not_in(_unfinished()), "evaluated"),
        (or_(_has_bids(), Tender.status == TenderStatus.UNDER_EVALUATION), "under_evaluation"),
        (Tender.status == TenderStatus.EVALUATED, "evaluated"),
        (
            or_(Tender.status == TenderStatus.BID_CLOSED, Tender.bid_submission_end <= func.now()),
            "bid_closed",
        ),
        (Tender.status == TenderStatus.PUBLISHED, "published"),
        else_="draft",
    )


def stage_of() -> ColumnElement[str | None]:
    """In a query on tenders: where the tender stands (TenderStage). None if it was cancelled
    or is still being drafted. Bidders can be entered before the closing date, so it is the
    bids that show that the technical evaluation has begun, not only the tender's status."""
    begun = (TenderStatus.BID_CLOSED, TenderStatus.UNDER_EVALUATION, TenderStatus.EVALUATED)
    return case(
        (Tender.status == TenderStatus.CANCELLED, None),
        (Tender.status == TenderStatus.AWARDED, "awarded"),
        (being_drafted(), None),
        (prices_opened(), "prices"),
        (
            or_(Tender.status.in_(begun), Tender.bid_submission_end <= func.now(), _has_bids()),
            "technical",
        ),
        else_="bids_open",
    )


def _counts(user: User) -> Select[*tuple[Any, ...]]:
    """(tender id, bids by result), for every tender that has bids."""
    stale = needing_review().subquery()
    is_stale = stale.c.id.is_not(None)
    answers = _answers().subquery()
    open_, answered = Bid.status.in_(UNDECIDED), answers.c.bid_id.is_not(None)
    wrong, unclear = func.coalesce(answers.c.wrong, 0), func.coalesce(answers.c.unclear, 0)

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
            number(open_).label("pending"),
            # The same reading of the answers as evaluation/results.py `summarise`
            number(
                ((Bid.status == BidStatus.QUALIFIED) & ~is_stale)
                | (open_ & answered & (wrong == 0) & (unclear == 0))
            ).label("so_far_qualified"),
            number(
                is_stale | Bid.status.in_(WAITING) | (open_ & (wrong == 0) & (unclear > 0))
            ).label("so_far_to_check"),
            number(
                ((Bid.status == BidStatus.DISQUALIFIED) & ~is_stale) | (open_ & (wrong > 0))
            ).label("so_far_not_met"),
            number(open_ & ~answered).label("so_far_unchecked"),
        )
        .join(Tender, Tender.id == Bid.tender_id)
        .outerjoin(stale, stale.c.id == Bid.id)
        .outerjoin(answers, answers.c.bid_id == Bid.id)
        .where(_mine(user), Bid.status != BidStatus.WITHDRAWN)
        .group_by(Bid.tender_id)
    )


def _answers() -> Select[*tuple[Any, ...]]:
    """For every bid that was checked against the checklist in force, its mandatory
    requirements: how many are not met, how many unclear, and which wait for a decision (how
    many, since when, their titles)."""
    final = func.coalesce(CriterionResult.officer_status, CriterionResult.system_status)
    mandatory = Criterion.mandatory.is_(True)
    waits = mandatory & or_(
        CriterionResult.officer_status.is_(None),
        Criterion.checklist_id.is_not(None)
        & CriterionResult.system_changed_since_decision.is_(True),
    )
    in_order = aggregate_order_by(Criterion.title, Criterion.sort_order, Criterion.code)
    return (
        select(
            CriterionResult.bid_id,
            func.count().filter(mandatory & (final == ResultStatus.NOT_MET)).label("wrong"),
            func.count().filter(mandatory & (final == ResultStatus.UNCLEAR)).label("unclear"),
            func.count().filter(waits).label("undecided"),
            func.min(CriterionResult.evaluated_at).filter(waits).label("since"),
            func.array_agg(in_order, type_=ARRAY(String)).filter(waits).label("titles"),
        )
        .join(Criterion, Criterion.id == CriterionResult.criterion_id)
        .outerjoin(
            TenderChecklist,
            (TenderChecklist.tender_id == Criterion.tender_id)
            & TenderChecklist.superseded_at.is_(None),
        )
        .where(Criterion.checklist_id.is_not_distinct_from(TenderChecklist.id))
        .group_by(CriterionResult.bid_id)
    )


def _low_prices() -> ColumnElement[bool]:
    """Unusually low, by the same limit as the price screens (pricing/limits.py)."""
    limits = []
    for category in available_templates():
        percent = low_percent(category)
        if percent is not None:
            most = Tender.estimated_cost * (1 - percent / 100)
            limits.append((Tender.work_category == category) & (Bid.quoted_amount < most))
    return or_(*limits) if limits else literal(False)


def _attention(user: User) -> CompoundSelect[*tuple[Any, ...]]:
    """Everything that waits for the officer; `rank` puts the most pressing kind first."""
    answers = _answers().subquery()
    nothing: dict[str, Any] = {
        "undecided": cast(null(), Integer),
        "missing": cast(null(), Integer),
        "percent_below": cast(null(), Numeric),
        "names": cast(null(), ARRAY(String)),
        "since": cast(null(), DateTime(timezone=True)),
    }

    def one(rank: int, kind: str, **known: Any) -> Select[*tuple[Any, ...]]:
        return (
            select(
                literal(rank).label("rank"),
                literal(kind).label("kind"),
                Tender.id.label("tender_id"),
                Tender.reference_no,
                Bid.id.label("bid_id"),
                Company.name.label("company"),
                *(value.label(name) for name, value in {**nothing, **known}.items()),
                Tender.created_at,
            )
            .select_from(Bid)
            .join(Tender, Tender.id == Bid.tender_id)
            .join(Company, Company.id == Bid.company_id)
            .where(_mine(user), Tender.status != TenderStatus.CANCELLED)
        )

    # Every bid has a result that stands, and these priced BOQs are still to be uploaded
    by_name = aggregate_order_by(Company.name, Company.name, Bid.id)
    no_boq = (
        select(
            Bid.tender_id,
            func.count().label("missing"),
            func.array_agg(by_name, type_=ARRAY(String)).label("companies"),
            func.min(cast(Bid.id, String)).label("first"),
        )
        .join(Tender, Tender.id == Bid.tender_id)
        .join(Company, Company.id == Bid.company_id)
        .where(
            Bid.status == BidStatus.QUALIFIED,
            Tender.status != TenderStatus.AWARDED,
            ~bids_ranked(),
            ~boq_uploaded(),
            Tender.id.not_in(_unfinished()),
        )
        .group_by(Bid.tender_id)
        .subquery()
    )
    below = func.round((1 - Bid.quoted_amount / Tender.estimated_cost) * 100, 1)
    return union_all(
        one(1, "verify_again").where(Bid.id.in_(needing_review())),
        one(
            2,
            "decide",
            undecided=answers.c.undecided,
            names=answers.c.titles,
            since=answers.c.since,
        )
        .join(answers, answers.c.bid_id == Bid.id)
        .where(Bid.status.in_(UNDECIDED), answers.c.undecided > 0),
        one(3, "low_price", percent_below=below).where(
            Bid.status == BidStatus.QUALIFIED, _low_prices()
        ),
        one(4, "upload_boq", missing=no_boq.c.missing, names=no_boq.c.companies).join(
            no_boq, cast(no_boq.c.first, Uuid) == Bid.id
        ),
        one(5, "letter_failed", since=BidShortfall.updated_at)
        .join(BidShortfall, BidShortfall.bid_id == Bid.id)
        .where(BidShortfall.resolved_at.is_(None), BidShortfall.email_status == EmailStatus.FAILED),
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
    waiting = _attention(user).subquery()
    todo, since = (
        await session.execute(select(func.count(), func.min(waiting.c.since)).select_from(waiting))
    ).one()
    return Summary(
        tenders=tenders,
        active_tenders=active,
        bids=BidCounts(**{k: int(n) for k, n in zip(BidCounts.model_fields, row, strict=True)}),
        attention=todo,
        attention_since=since,
    )


async def attention(session: AsyncSession, user: User, limit: int, offset: int) -> AttentionPage:
    items = _attention(user).subquery()
    rows = await session.execute(
        select(items)
        .order_by(items.c.rank, items.c.created_at.desc(), items.c.company, items.c.bid_id)
        .limit(limit)
        .offset(offset)
    )
    fields = AttentionItem.model_fields
    return AttentionPage(
        items=[
            AttentionItem(**{**{k: row[k] for k in fields}, "names": (row["names"] or [])[:3]})
            for row in rows.mappings()
        ],
        total=await _number(session, _attention(user)),
        limit=limit,
        offset=offset,
    )


async def _overviews(
    session: AsyncSession, user: User, rows: list[tuple[Tender, str]]
) -> list[TenderOverview]:
    ids = [tender.id for tender, _ in rows]
    counted = await session.execute(_counts(user).where(Bid.tender_id.in_(ids)))
    counts = {
        row["tender_id"]: (
            BidCounts(**{k: row[k] for k in BidCounts.model_fields}),
            BidsSoFar(**{k: row[f"so_far_{k}"] for k in BidsSoFar.model_fields}),
        )
        for row in counted.mappings()
    }
    items = []
    for tender, state in rows:
        ranking = await saved_ranking(session, tender)  # no query if it is not ranked
        results, so_far = counts.get(tender.id, (BidCounts(), BidsSoFar()))
        items.append(
            TenderOverview(
                id=tender.id,
                reference_no=tender.reference_no,
                title=tender.title,
                status=tender.status,
                state=cast_type(TenderState, state),
                source=tender.source,
                estimated_cost=tender.estimated_cost,
                bid_submission_end=tender.bid_submission_end,
                region=tender.region,
                created_at=tender.created_at,
                bids=results,
                so_far=so_far,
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
    return items


async def tender(session: AsyncSession, user: User, tender_id: uuid.UUID) -> TenderOverview:
    """One tender as in the list."""
    found = await get_tender_for(session, user, tender_id)
    state = await session.scalar(select(state_of()).where(Tender.id == found.id)) or "draft"
    return (await _overviews(session, user, [(found, state)]))[0]


async def tenders(
    session: AsyncSession,
    user: User,
    limit: int,
    offset: int,
    *,
    status: TenderStatus | None = None,
    state: TenderState | None = None,
    stage: TenderStage | None = None,
    source: TenderSource | None = None,
    region: str | None = None,
    created_from: date | None = None,
    created_to: date | None = None,
    search: str | None = None,
    sort: Literal["created", "bid_end"] = "created",
) -> TenderPage:
    """The newest tenders first (or the latest closing date, those without one before it), each
    with its bids by result and the state of its ranking."""
    word = state_of()
    chosen = select(Tender, word.label("state")).where(_mine(user))
    if status is not None:
        chosen = chosen.where(Tender.status == status)
    if state is not None:
        chosen = chosen.where(word == state)
    if stage is not None:
        chosen = chosen.where(stage_of() == stage)
    if source is not None:
        chosen = chosen.where(Tender.source == source)
    if region is not None:
        chosen = chosen.where(Tender.region == region)
    if created_from is not None:  # days in India
        chosen = chosen.where(Tender.created_at >= datetime.combine(created_from, time(), IST))
    if created_to is not None:
        after = datetime.combine(created_to + timedelta(days=1), time(), IST)
        chosen = chosen.where(Tender.created_at < after)
    if search and (words := search.strip()):
        chosen = chosen.where(
            or_(
                Tender.reference_no.icontains(words, autoescape=True),
                Tender.title.icontains(words, autoescape=True),
            )
        )
    order: list[Any] = [Tender.created_at.desc(), Tender.id]
    if sort == "bid_end":
        order.insert(0, Tender.bid_submission_end.desc().nulls_first())
    rows = await session.execute(chosen.order_by(*order).limit(limit).offset(offset))
    return TenderPage(
        items=await _overviews(session, user, [(row[0], row[1]) for row in rows]),
        total=await _number(session, chosen.with_only_columns(Tender.id)),
        limit=limit,
        offset=offset,
    )


async def bids(
    session: AsyncSession, user: User, tender_id: uuid.UUID, limit: int, offset: int
) -> BidPage:
    """The bids of one tender in the order they were added, with what is left to do."""
    tender = await get_tender_for(session, user, tender_id)
    chosen = select(Bid.id).where(Bid.tender_id == tender.id, Bid.status != BidStatus.WITHDRAWN)
    answers = _answers().subquery()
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
            func.coalesce(answers.c.undecided, 0),
            func.coalesce(files.c.number, 0),
            func.coalesce(files.c.pending, 0),
        )
        .join(Company, Company.id == Bid.company_id)
        .outerjoin(answers, answers.c.bid_id == Bid.id)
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
