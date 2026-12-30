"""The officer's home: where every tender stands, the coming dates, and what was done lately.

Reads only, and only what is stored: a date that no paper gave, or a step that nobody
recorded, is not here. Limited to the user's department, as in queries.py.
"""

import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any, get_args

from sqlalchemy import and_, case, func, literal, null, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AuditLog,
    Bid,
    BidShortfall,
    BidStatus,
    Company,
    Document,
    DraftStatus,
    Tender,
    TenderDraft,
    TenderStatus,
    User,
)
from app.modules.dashboard.queries import being_drafted, of_department, stage_of
from app.modules.dashboard.schemas import (
    ActivityItem,
    ActivityList,
    DateList,
    ImportantDate,
    Pipeline,
    PipelineItem,
    PipelineStage,
    Stage,
)
from app.modules.drafting.documents.values import parse_datetime
from app.modules.tenders.facts import IST

NEW_FOR = timedelta(days=2)
MOST_DATES = 50


def _draft_value(name: str) -> Any:
    return func.nullif(func.trim(TenderDraft.fields[(name, "value")].astext), "")


async def pipeline(session: AsyncSession, user: User, newest: int) -> Pipeline:
    """How many tenders are at each stage, and the newest few of them."""

    async def by_stage(source: Any) -> dict[str, tuple[int, list[PipelineItem]]]:
        rows = source.subquery()
        numbered = select(
            rows,
            func.count().over(partition_by=rows.c.stage).label("total"),
            func.row_number()
            .over(partition_by=rows.c.stage, order_by=(rows.c.made.desc(), rows.c.id))
            .label("place"),
        ).subquery()
        found: dict[str, tuple[int, list[PipelineItem]]] = {}
        for row in await session.execute(
            select(numbered).where(numbered.c.place <= newest).order_by(numbered.c.place)
        ):
            item = PipelineItem(
                id=row.id,
                reference=row.reference,
                title=row.title,
                bids_close=row.bids_close,
                bidders=row.bidders,
            )
            found.setdefault(row.stage, (row.total, []))[1].append(item)
        return found

    stage = stage_of()
    bidders = (
        select(func.count(Bid.id))
        .where(Bid.tender_id == Tender.id, Bid.status != BidStatus.WITHDRAWN)
        .correlate(Tender)
        .scalar_subquery()
    )
    tenders = await by_stage(
        select(
            Tender.id,
            Tender.reference_no.label("reference"),
            Tender.title,
            Tender.created_at.label("made"),
            Tender.bid_submission_end.label("bids_close"),
            bidders.label("bidders"),
            stage.label("stage"),
        ).where(of_department(user, Tender), stage.is_not(None))
    )
    drafts = await by_stage(
        select(
            TenderDraft.id,
            _draft_value("notice_no").label("reference"),
            _draft_value("name_of_work").label("title"),
            TenderDraft.updated_at.label("made"),
            null().label("bids_close"),
            null().label("bidders"),
            literal("drafting").label("stage"),
        ).where(of_department(user, TenderDraft), TenderDraft.status != DraftStatus.APPROVED)
    )
    found = {**tenders, **drafts}
    return Pipeline(
        stages=[
            PipelineStage(stage=name, total=found[name][0], newest=found[name][1])
            if name in found
            else PipelineStage(stage=name, total=0, newest=[])
            for name in get_args(Stage)
        ]
    )


# A pre-bid meeting is written in words: "05.01.2027 @ 12.00 hrs, Bandra", or "Not Applicable"
_DAY = re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b")


def _moment(raw: Any) -> tuple[date, datetime | None] | None:
    """The Indian day, and the time if there is one, of a value kept with a generated tender."""
    text = str(raw or "").strip()
    try:
        at = parse_datetime(text).astimezone(IST)
        return at.date(), at if len(text) > len("2027-01-05") else None
    except ValueError:
        pass
    if found := _DAY.search(text):
        day, month, year = map(int, found.groups())
        try:
            return date(year, month, day), None
        except ValueError:
            return None
    return None


def _dates_of(tender: Any) -> Iterator[tuple[str, date, datetime | None]]:
    if tender.bid_submission_end:
        end = tender.bid_submission_end.astimezone(IST)
        yield "bid_end", end.date(), end
    paper = tender.paper or {}
    both = not paper.get("financial_opening_at")  # one date for both envelopes
    names = {
        "prebid": "prebid",
        "opening_at": "opening" if both else "technical_opening",
        "financial_opening_at": "price_opening",
    }
    for name, kind in names.items():
        if moment := _moment(paper.get(name)):
            yield kind, *moment


async def important_dates(session: AsyncSession, user: User, days: int) -> DateList:
    """From today on: replies due from bidders, and the dates in the tenders' papers."""
    now = datetime.now(UTC)
    today = now.astimezone(IST).date()
    last = today + timedelta(days=days)
    first_moment = datetime.combine(today, datetime.min.time(), IST)
    after_last = datetime.combine(last + timedelta(days=1), datetime.min.time(), IST)
    items: list[ImportantDate] = []

    def add(kind: str, on: date, at: datetime | None, added: datetime, **about: Any) -> None:
        items.append(
            ImportantDate.model_validate(
                {
                    "kind": kind,
                    "on": on,
                    "at": at,
                    "days_left": (on - today).days,
                    "is_new": now - added < NEW_FOR,
                    **about,
                }
            )
        )

    replies = await session.execute(
        select(
            BidShortfall.reply_by,
            BidShortfall.created_at,
            Tender.id,
            Tender.reference_no,
            Tender.title,
            Bid.id.label("bid_id"),
            Company.name,
        )
        .join(Bid, Bid.id == BidShortfall.bid_id)
        .join(Tender, Tender.id == Bid.tender_id)
        .join(Company, Company.id == Bid.company_id)
        .where(
            of_department(user, Tender),
            Tender.status != TenderStatus.CANCELLED,
            Bid.status == BidStatus.SHORTFALL,
            BidShortfall.resolved_at.is_(None),
            BidShortfall.reply_by.between(today, last),
        )
        .order_by(BidShortfall.reply_by, Bid.id)
        .limit(MOST_DATES)
    )
    for row in replies:
        about = {"tender_id": row.id, "reference_no": row.reference_no, "title": row.title}
        add(
            *("shortfall_reply", row.reply_by, None, row.created_at),
            **about,
            bid_id=row.bid_id,
            company=row.name,
        )

    paper = Tender.details["from_draft"]
    # The times are ISO texts, so they can be compared as they are
    in_paper = [
        paper[name].astext.between(today.isoformat(), f"{last.isoformat()}~")
        for name in ("opening_at", "financial_opening_at")
    ]
    tenders = await session.execute(
        select(
            Tender.id,
            Tender.reference_no,
            Tender.title,
            Tender.bid_submission_end,
            Tender.created_at,
            paper.label("paper"),
        ).where(
            of_department(user, Tender),
            Tender.status.not_in((TenderStatus.CANCELLED, TenderStatus.AWARDED)),
            ~being_drafted(),
            or_(
                and_(
                    Tender.bid_submission_end >= first_moment,
                    Tender.bid_submission_end < after_last,
                ),
                *in_paper,
                # In words, so it can only be read here; an old tender's meeting is over
                paper["prebid"].astext.is_not(None) & (Tender.created_at > now - timedelta(365)),
            ),
        )
    )
    for tender in tenders:
        about = {
            "tender_id": tender.id,
            "reference_no": tender.reference_no,
            "title": tender.title,
        }
        for kind, on, at in _dates_of(tender):
            if today <= on <= last:
                add(kind, on, at, tender.created_at, **about)

    items.sort(key=lambda i: (i.on, i.at or first_moment, i.reference_no, i.kind))
    return DateList(items=items[:MOST_DATES])


# What a colleague would tell: looking at a page or signing in is not among it
SHOWN = {
    "tender.created": "tender_added",
    "document.identified_by_ai": "ai_read",
    "checklist.confirmed": "checklist_confirmed",
    "bid.shortfall_sent": "shortfall_sent",
    "bid.finalized": "finalized",
    "price.boq_uploaded": "boq_uploaded",
    "price.ranked": "ranked",
    "report.generated": "report_made",
    "tender_draft.generated": "draft_saved",
    "tender_draft.approved": "draft_approved",
}


async def activity(
    session: AsyncSession, user: User, limit: int, mine_today: bool = False
) -> ActivityList:
    """The latest steps from the audit log. The same step about the same thing is shown once
    (a bidder's ten files that the AI read are one line)."""
    about, what = AuditLog.entity_id, AuditLog.entity_type
    shown, mine = set(SHOWN), []
    if mine_today:
        shown.remove("document.identified_by_ai")  # the AI's work, whoever uploaded the file
        midnight = datetime.combine(datetime.now(IST).date(), datetime.min.time(), IST)
        mine = [AuditLog.actor_user_id == user.id, AuditLog.created_at >= midnight]
    rows = await session.execute(
        select(
            AuditLog.action,
            AuditLog.created_at,
            AuditLog.actor_user_id,
            User.full_name,
            Tender.id.label("tender_id"),
            Tender.reference_no,
            Bid.id.label("bid_id"),
            Company.name.label("company"),
            TenderDraft.id.label("draft_id"),
            _draft_value("notice_no").label("notice_no"),
            Document.quality["pages"].astext.label("pages"),
            AuditLog.after["version"].astext.label("version"),
            AuditLog.after["status"].astext.label("status"),
        )
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .outerjoin(Document, and_(what == "document", Document.id == about))
        .outerjoin(Bid, Bid.id == case((what == "bid", about), else_=Document.bid_id))
        .outerjoin(Company, Company.id == Bid.company_id)
        .outerjoin(Tender, Tender.id == case((what == "tender", about), else_=Bid.tender_id))
        .outerjoin(TenderDraft, and_(what == "tender_draft", TenderDraft.id == about))
        .where(
            AuditLog.action.in_(shown),
            *mine,
            # What it was about is still there, and belongs to the user's department
            or_(
                Tender.id.is_not(None) & of_department(user, Tender),
                TenderDraft.id.is_not(None) & of_department(user, TenderDraft),
            ),
        )
        .order_by(AuditLog.created_at.desc(), AuditLog.id)
        .limit(limit * 10)
    )
    items: dict[tuple[Any, ...], ActivityItem] = {}
    for row in rows:
        kind = SHOWN[row.action]
        key = (kind, row.bid_id or row.tender_id or row.draft_id)
        if key in items or len(items) == limit:
            continue
        number = row.pages if kind == "ai_read" else row.version
        items[key] = ActivityItem.model_validate(
            {
                "kind": kind,
                "at": row.created_at,
                "by": row.full_name,
                "by_me": row.actor_user_id == user.id,
                "tender_id": row.tender_id,
                "reference_no": row.reference_no,
                "bid_id": row.bid_id,
                "company": row.company,
                "draft_id": row.draft_id,
                "notice_no": row.notice_no,
                "number": int(number) if number and number.isdigit() else None,
                "status": row.status if kind == "finalized" else None,
            }
        )
    return ActivityList(items=list(items.values()))
