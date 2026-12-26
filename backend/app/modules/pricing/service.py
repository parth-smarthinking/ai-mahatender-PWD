"""Price evaluation, persisted rankings, and comparative statements."""

import asyncio
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import IO, Any

from sqlalchemy import ColumnElement, Numeric, String, cast, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import AuditLog, Bid, BidStatus, Company, Tender, User
from app.modules.documents.validation import XLS, XLSX, UploadRejected, check_upload
from app.modules.evaluation.validity import (
    FINAL_BID_STATUSES,
    REVERIFICATION_REQUIRED,
    final_decisions_needing_review,
    technical_results_changed,
    technical_revision,
)
from app.modules.pricing.boq_sheet import BoqRow, read_priced_boq
from app.modules.pricing.comparative_xlsx import SheetBidder, SheetData, build
from app.modules.pricing.limits import low_percent, percent_of, unusually_low
from app.modules.pricing.schemas import (
    Blocker,
    PriceBidder,
    PriceItem,
    PriceRank,
    PriceRanking,
    PriceState,
)
from app.modules.pricing.sheet import (
    KEY,
    amount,
    items_of,
    rank,
    ranked_entry,
    ranked_of,
    rates_of,
    saved,
    state,
    take_boq,
)
from app.modules.tenders.locking import lock_tender
from app.services.access import get_tender_for
from app.services.audit import record_audit

COMPARATIVE = "price.comparative_downloaded"  # the audit entry


class PricingConflict(Exception):
    """The current pricing or technical state prevents this operation."""


class PricedBidNotFound(Exception):
    """The requested bid or its priced BOQ is absent."""


def bids_ranked() -> ColumnElement[bool]:
    """In a query on tenders: are the tender's bids ranked?"""
    return func.coalesce(func.jsonb_typeof(Tender.details[(KEY, "ranked")]) == "object", False)


def boq_uploaded() -> ColumnElement[bool]:
    """In a query on tenders and their bids: is this bid's priced BOQ uploaded?"""
    return func.coalesce(Tender.details[(KEY, "bids")].has_key(cast(Bid.id, String)), False)


def prices_opened() -> ColumnElement[bool]:
    """In a query on tenders: is a priced BOQ uploaded, or are the bids ranked already?"""
    empty = cast({}, JSONB)
    return or_(bids_ranked(), func.coalesce(Tender.details[(KEY, "bids")], empty) != empty)


def ranked_bidders() -> ColumnElement[int]:
    """In a query on tenders whose bids are ranked: how many bids are in the order?"""
    return func.jsonb_array_length(Tender.details[(KEY, "ranked", "order")])


def lowest_total() -> ColumnElement[Decimal]:
    """In a query on tenders whose bids are ranked: L1's total (the order begins with it)."""
    return cast(Tender.details[(KEY, "ranked", "order", "0", "total")].astext, Numeric)


async def _bids(session: AsyncSession, tender: Tender) -> list[tuple[Bid, Company]]:
    """The tender's bids (not withdrawn), oldest first, with their companies."""
    rows = await session.execute(
        select(Bid, Company)
        .join(Company, Company.id == Bid.company_id)
        .where(Bid.tender_id == tender.id, Bid.status != BidStatus.WITHDRAWN)
        .order_by(Bid.created_at, Bid.id)
    )
    return [(bid, company) for bid, company in rows.tuples()]


def _blocker(
    price: dict[str, Any], bids: list[tuple[Bid, Company]], needs_review: bool
) -> tuple[Blocker, str] | None:
    """Why the bids can't be ranked now: as a word, and as a sentence. None: they can."""
    if price.get("ranked"):
        return "ranked", "The bids are already ranked"
    if needs_review:
        return "verify_again", REVERIFICATION_REQUIRED
    if any(bid.status not in FINAL_BID_STATUSES for bid, _ in bids):
        return "open_results", "Finish the technical evaluation of every bid first"
    qualified = [str(bid.id) for bid, _ in bids if bid.status == BidStatus.QUALIFIED]
    if not qualified:
        return "none_qualified", "No bid is qualified"
    missing = [b for b in qualified if b not in price["bids"]]
    if missing:
        return (
            "boq_missing",
            f"Upload the priced BOQ of every qualified bidder ({len(missing)} missing)",
        )
    return None


async def _stale(
    session: AsyncSession,
    tender: Tender,
    price: dict[str, Any],
    bids: list[tuple[Bid, Company]],
    needs_review: bool,
) -> bool:
    """Is the saved ranking from other technical results than the ones that stand now?"""
    if needs_review or any(bid.status not in FINAL_BID_STATUSES for bid, _ in bids):
        return True
    qualified = {str(bid.id) for bid, _ in bids if bid.status == BidStatus.QUALIFIED}
    if {r.bid_id for r in ranked_of(price)} != qualified:
        return True
    ranked = price["ranked"]
    return await technical_results_changed(
        session,
        tender,
        [bid for bid, _ in bids],
        ranked.get("technical_revision"),
        datetime.fromisoformat(ranked["at"]),
    )


async def _ranking(
    session: AsyncSession,
    tender: Tender,
    price: dict[str, Any],
    bids: list[tuple[Bid, Company]],
    needs_review: bool,
) -> PriceRanking | None:
    ranked = price.get("ranked")
    if not ranked:
        return None
    names = {str(bid.id): company.name for bid, company in bids}
    order = ranked_of(price)
    estimate, limit = tender.estimated_cost, low_percent(tender.work_category)
    return PriceRanking(
        at=datetime.fromisoformat(ranked["at"]),
        by=ranked["by"],
        stale=await _stale(session, tender, price, bids, needs_review),
        order=[
            PriceRank(
                bid_id=uuid.UUID(r.bid_id),
                company=names.get(r.bid_id, "(bid removed)"),
                rank=r.rank,
                tie=r.tie,
                label=r.label,
                total=r.total,
                percent=percent_of(r.total, estimate),
                over_lowest=r.total - order[0].total,
                unusually_low=unusually_low(r.total, estimate, limit),
            )
            for r in order
        ],
    )


async def saved_ranking(session: AsyncSession, tender: Tender) -> PriceRanking | None:
    """The tender's ranking and whether it still stands, for other features to show. None, and
    no query, if the bids are not ranked. The caller has checked that the user may see it."""
    price = state(tender.details)
    if not price.get("ranked"):
        return None
    bids = await _bids(session, tender)
    needs_review = bool(await final_decisions_needing_review(session, tender, [b for b, _ in bids]))
    return await _ranking(session, tender, price, bids, needs_review)


async def _state(
    session: AsyncSession, tender: Tender, price: dict[str, Any], bids: list[tuple[Bid, Company]]
) -> PriceState:
    needs_review = bool(await final_decisions_needing_review(session, tender, [b for b, _ in bids]))
    items = items_of(price)
    estimated = [
        amount(i.qty, i.estimated_rate)
        for i in items
        if i.qty is not None and i.estimated_rate is not None
    ]
    bidders = []
    for bid, company in bids:
        if bid.status != BidStatus.QUALIFIED:
            continue
        entry = price["bids"].get(str(bid.id))
        bidders.append(
            PriceBidder(
                bid_id=bid.id,
                company=company.name,
                official_bid_id=bid.official_bid_id,
                gstin=company.gstin,
                total=Decimal(entry["total"]) if entry else None,
                file=entry["file"] if entry else None,
                uploaded_by=entry["by"] if entry else None,
                uploaded_at=datetime.fromisoformat(entry["at"]) if entry else None,
                rates=rates_of(price, str(bid.id)),
            )
        )
    ranking = await _ranking(session, tender, price, bids, needs_review)
    blocker = _blocker(price, bids, needs_review)
    return PriceState(
        items=[PriceItem(**vars(i)) for i in items],
        estimated_total=sum(estimated, Decimal(0)) if estimated else None,
        bidders=bidders,
        can_rank=blocker is None,
        rank_blocker=blocker[1] if blocker and not ranking else None,
        rank_blocker_kind=blocker[0] if blocker and not ranking else None,
        ranking=ranking,
        estimated_cost=tender.estimated_cost,
        low_percent=low_percent(tender.work_category),
        comparative_at=await _comparative_at(session, tender, ranking),
    )


async def _comparative_at(
    session: AsyncSession, tender: Tender, ranking: PriceRanking | None
) -> datetime | None:
    if ranking is None:
        return None
    return await session.scalar(
        select(func.max(AuditLog.created_at)).where(
            AuditLog.action == COMPARATIVE,
            AuditLog.entity_id == tender.id,
            AuditLog.created_at > ranking.at,
        )
    )


async def _locked(session: AsyncSession, user: User, tender_id: uuid.UUID) -> Tender:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)  # one change at a time; reloads the details
    return tender


async def get_price(tender_id: uuid.UUID, session: AsyncSession, user: User) -> PriceState:
    tender = await get_tender_for(session, user, tender_id)
    return await _state(session, tender, state(tender.details), await _bids(session, tender))


def _qualified_bid(bids: list[tuple[Bid, Company]], bid_id: uuid.UUID) -> Bid:
    bid = next((b for b, _ in bids if b.id == bid_id), None)
    if bid is None:
        raise PricedBidNotFound("Bid not found")
    if bid.status != BidStatus.QUALIFIED:
        raise PricingConflict("Only a bid finalised as qualified has its price evaluated")
    return bid


def _read_boq(file: IO[bytes], filename: str, max_bytes: int) -> tuple[list[BoqRow], str]:
    checked = check_upload(file, filename, max_bytes, allow_legacy_boq=True)
    if checked.kind not in (XLS, XLSX):
        raise UploadRejected("Upload the priced BOQ as an Excel file")
    return read_priced_boq(file.read()), checked.sha256


async def upload_boq(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: AsyncSession,
    user: User,
    *,
    file: IO[bytes],
    filename: str | None,
) -> PriceState:
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    rows, sha256 = await asyncio.to_thread(_read_boq, file, filename or "", max_bytes)

    tender = await _locked(session, user, tender_id)
    bids = await _bids(session, tender)
    bid = _qualified_bid(bids, bid_id)
    price = state(tender.details)
    if price.get("ranked"):
        raise PricingConflict("The bids are ranked: re-open the prices to change them")
    previous = price["bids"].get(str(bid.id))
    if previous and len(price["bids"]) == 1:
        price["items"] = []  # the only BOQ is being replaced: its items go with it
    rates, total = take_boq(price, rows)
    price["bids"][str(bid.id)] = {
        "rates": rates,
        "total": str(total),
        "file": (filename or "BOQ")[:200],
        "sha256": sha256,
        "by": user.full_name,
        "at": datetime.now(UTC).isoformat(),
    }
    tender.details = saved(tender.details, price)
    record_audit(
        session,
        action="price.boq_uploaded",
        entity_type="bid",
        entity_id=bid.id,
        actor=user,
        before={"total": previous["total"]} if previous else None,
        after={"total": str(total), "file": filename, "sha256": sha256},
    )
    await session.commit()
    return await _state(session, tender, price, bids)


async def remove_boq(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: AsyncSession, user: User
) -> PriceState:
    tender = await _locked(session, user, tender_id)
    bids = await _bids(session, tender)
    price = state(tender.details)
    if price.get("ranked"):
        raise PricingConflict("The bids are ranked: re-open the prices to change them")
    previous = price["bids"].pop(str(bid_id), None)
    if previous is None:
        raise PricedBidNotFound("This bid has no priced BOQ")
    if not price["bids"]:
        price["items"] = []  # the next BOQ uploaded sets the items again
    tender.details = saved(tender.details, price)
    record_audit(
        session,
        action="price.boq_removed",
        entity_type="bid",
        entity_id=bid_id,
        actor=user,
        before={"total": previous["total"], "file": previous["file"]},
    )
    await session.commit()
    return await _state(session, tender, price, bids)


async def rank_bids(tender_id: uuid.UUID, session: AsyncSession, user: User) -> PriceState:
    tender = await _locked(session, user, tender_id)
    bids = await _bids(session, tender)
    price = state(tender.details)
    needs_review = bool(await final_decisions_needing_review(session, tender, [b for b, _ in bids]))
    if blocker := _blocker(price, bids, needs_review):
        raise PricingConflict(blocker[1])
    totals = {
        str(bid.id): Decimal(price["bids"][str(bid.id)]["total"])
        for bid, _ in bids
        if bid.status == BidStatus.QUALIFIED
    }
    ranks = rank(totals)
    revision = await technical_revision(session, tender, [b for b, _ in bids])
    price["ranked"] = {
        **ranked_entry(ranks, user.full_name),
        "technical_revision": revision,  # the technical results this order was made from
    }
    tender.details = saved(tender.details, price)
    for bid, _ in bids:  # the quoted amount is known (shown on other screens) once ranked
        if str(bid.id) in totals:
            bid.quoted_amount = totals[str(bid.id)]
    record_audit(
        session,
        action="price.ranked",
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        after={
            "technical_revision": revision,
            "order": [{"bid_id": r.bid_id, "rank": r.label, "total": str(r.total)} for r in ranks],
        },
    )
    await session.commit()
    return await _state(session, tender, price, bids)


async def reopen_prices(
    tender_id: uuid.UUID, session: AsyncSession, user: User, *, reason: str
) -> PriceState:
    tender = await _locked(session, user, tender_id)
    bids = await _bids(session, tender)
    price = state(tender.details)
    ranked = price.pop("ranked", None)
    if not ranked:
        raise PricingConflict("The bids are not ranked")
    tender.details = saved(tender.details, price)
    ranked_ids = {r["bid_id"] for r in ranked["order"]}
    for bid, _ in bids:
        if str(bid.id) in ranked_ids:
            bid.quoted_amount = None
    record_audit(
        session,
        action="price.reopened",
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        before={"order": ranked["order"], "ranked_by": ranked["by"], "ranked_at": ranked["at"]},
        after={"reason": reason},
    )
    await session.commit()
    return await _state(session, tender, price, bids)


async def comparative_statement(
    tender_id: uuid.UUID,
    session: AsyncSession,
    user: User,
    *,
    office: str,
    authority: str,
) -> tuple[bytes, str]:
    tender = await _locked(session, user, tender_id)
    bids = await _bids(session, tender)
    price = state(tender.details)
    ranks = ranked_of(price)
    if not ranks:
        raise PricingConflict("Rank the bids first")
    needs_review = bool(await final_decisions_needing_review(session, tender, [b for b, _ in bids]))
    if await _stale(session, tender, price, bids, needs_review):
        raise PricingConflict("The technical results changed after ranking: re-open and rank again")
    by_id = {str(bid.id): (bid, company) for bid, company in bids}
    bidders = []
    for r in ranks:
        bid, company = by_id[r.bid_id]
        bidders.append(
            SheetBidder(
                bid_id=r.bid_id,
                company=company.name,
                gstin=company.gstin,
                official_bid_id=bid.official_bid_id,
                rates=rates_of(price, r.bid_id),
            )
        )
    data = SheetData(
        office=office,
        created_by=user.full_name,
        created_at=datetime.now(UTC),
        tender_title=tender.title,
        tender_id=tender.reference_no,
        authority=authority,
        items=items_of(price),
        bidders=bidders,
    )
    content = await asyncio.to_thread(build, data)
    record_audit(
        session,
        action=COMPARATIVE,
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        after={
            "order": [{"bid_id": r.bid_id, "rank": r.label, "total": str(r.total)} for r in ranks]
        },
    )
    await session.commit()
    filename = f"Comparative-Statement-{tender.reference_no.replace('/', '-')}.xlsx"
    return content, filename
