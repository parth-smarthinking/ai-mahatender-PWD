"""Price evaluation of the bids finalised as qualified. No AI here.

GET    /api/v1/tenders/{id}/price                       the price sheet: items, bidders, ranking
POST   /api/v1/tenders/{id}/price/bids/{bid_id}/boq     upload a bidder's priced BOQ (Excel)
DELETE /api/v1/tenders/{id}/price/bids/{bid_id}/boq     remove it (a wrong file), before ranking
POST   /api/v1/tenders/{id}/price/rank                  rank by total: L1, L2, ...; locks prices
POST   /api/v1/tenders/{id}/price/reopen                undo the ranking (a reason is required)
POST   /api/v1/tenders/{id}/price/comparative           the comparative statement (.xlsx)

The officer downloads each qualified bidder's priced BOQ from the e-tender portal after
Envelope 2 is opened and uploads it here. The file is read and not kept: only the rates are
saved (tenders.details["price"], app/price/sheet.py). Ranking sets each bid's quoted amount
(its total; other screens show it from then on) and re-opening clears it.
The Excel is made fresh on every request and not stored. Everything is audited.
"""

import asyncio
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import select

from app.api.deps import require_roles
from app.core.config import get_settings
from app.core.db import SessionDep
from app.models import Bid, BidStatus, Company, Tender, User, UserRole
from app.price.boq_sheet import BoqError, read_priced_boq
from app.price.comparative_xlsx import SheetBidder, SheetData, build
from app.price.sheet import (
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
from app.schemas.price import (
    ComparativeCreate,
    PriceBidder,
    PriceItem,
    PriceRank,
    PriceRanking,
    PriceReopen,
    PriceState,
)
from app.services.access import get_tender_for
from app.services.audit import record_audit
from app.services.checklists import lock_tender
from app.services.uploads import XLS, XLSX, UploadRejected, check_upload

router = APIRouter(prefix="/tenders", tags=["price evaluation"])

Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
Staff = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER, UserRole.EVALUATOR))
]

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FINAL = (BidStatus.QUALIFIED, BidStatus.DISQUALIFIED)


def _conflict(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, detail)


async def _bids(session: SessionDep, tender: Tender) -> list[tuple[Bid, Company]]:
    """The tender's bids (not withdrawn), oldest first, with their companies."""
    rows = await session.execute(
        select(Bid, Company)
        .join(Company, Company.id == Bid.company_id)
        .where(Bid.tender_id == tender.id, Bid.status != BidStatus.WITHDRAWN)
        .order_by(Bid.created_at, Bid.id)
    )
    return [(bid, company) for bid, company in rows.tuples()]


def _blocker(price: dict[str, Any], bids: list[tuple[Bid, Company]]) -> str | None:
    if price.get("ranked"):
        return "The bids are already ranked"
    if any(bid.status not in FINAL for bid, _ in bids):
        return "Finish the technical evaluation of every bid first"
    qualified = [str(bid.id) for bid, _ in bids if bid.status == BidStatus.QUALIFIED]
    if not qualified:
        return "No bid is qualified"
    missing = [b for b in qualified if b not in price["bids"]]
    if missing:
        return f"Upload the priced BOQ of every qualified bidder ({len(missing)} missing)"
    return None


def _stale(price: dict[str, Any], bids: list[tuple[Bid, Company]]) -> bool:
    qualified = {str(bid.id) for bid, _ in bids if bid.status == BidStatus.QUALIFIED}
    return {r.bid_id for r in ranked_of(price)} != qualified


def _state(price: dict[str, Any], bids: list[tuple[Bid, Company]]) -> PriceState:
    items = items_of(price)
    estimated = [
        amount(i.qty, i.estimated_rate)
        for i in items
        if i.qty is not None and i.estimated_rate is not None
    ]
    names = {str(bid.id): company.name for bid, company in bids}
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
            )
        )
    ranking = None
    if ranked := price.get("ranked"):
        ranking = PriceRanking(
            at=datetime.fromisoformat(ranked["at"]),
            by=ranked["by"],
            stale=_stale(price, bids),
            order=[
                PriceRank(
                    bid_id=uuid.UUID(r.bid_id),
                    company=names.get(r.bid_id, "(bid removed)"),
                    rank=r.rank,
                    tie=r.tie,
                    label=r.label,
                    total=r.total,
                )
                for r in ranked_of(price)
            ],
        )
    blocker = _blocker(price, bids)
    return PriceState(
        items=[PriceItem(**vars(i)) for i in items],
        estimated_total=sum(estimated, Decimal(0)) if estimated else None,
        bidders=bidders,
        can_rank=blocker is None,
        rank_blocker=None if price.get("ranked") else blocker,
        ranking=ranking,
    )


async def _locked(session: SessionDep, user: User, tender_id: uuid.UUID) -> Tender:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)  # one change at a time; reloads the details
    return tender


@router.get("/{tender_id}/price", response_model=PriceState)
async def get_price(tender_id: uuid.UUID, session: SessionDep, user: Staff) -> PriceState:
    tender = await get_tender_for(session, user, tender_id)
    return _state(state(tender.details), await _bids(session, tender))


def _qualified_bid(bids: list[tuple[Bid, Company]], bid_id: uuid.UUID) -> Bid:
    bid = next((b for b, _ in bids if b.id == bid_id), None)
    if bid is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bid not found")
    if bid.status != BidStatus.QUALIFIED:
        raise _conflict("Only a bid finalised as qualified has its price evaluated")
    return bid


@router.post("/{tender_id}/price/bids/{bid_id}/boq", response_model=PriceState)
async def upload_boq(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    file: Annotated[UploadFile, File()],
    session: SessionDep,
    user: Officer,
) -> PriceState:
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    try:
        checked = check_upload(file.file, file.filename or "", max_bytes, allow_legacy_boq=True)
    except UploadRejected as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    if checked.kind not in (XLS, XLSX):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Upload the priced BOQ as an Excel file"
        )
    data = file.file.read()
    try:
        rows = await asyncio.to_thread(read_priced_boq, data)
    except BoqError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None

    tender = await _locked(session, user, tender_id)
    bids = await _bids(session, tender)
    bid = _qualified_bid(bids, bid_id)
    price = state(tender.details)
    if price.get("ranked"):
        raise _conflict("The bids are ranked: re-open the prices to change them")
    previous = price["bids"].get(str(bid.id))
    if previous and len(price["bids"]) == 1:
        price["items"] = []  # the only BOQ is being replaced: its items go with it
    try:
        rates, total = take_boq(price, rows)
    except BoqError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    price["bids"][str(bid.id)] = {
        "rates": rates,
        "total": str(total),
        "file": (file.filename or "BOQ")[:200],
        "sha256": checked.sha256,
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
        after={"total": str(total), "file": file.filename, "sha256": checked.sha256},
    )
    await session.commit()
    return _state(price, bids)


@router.delete("/{tender_id}/price/bids/{bid_id}/boq", response_model=PriceState)
async def remove_boq(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Officer
) -> PriceState:
    tender = await _locked(session, user, tender_id)
    bids = await _bids(session, tender)
    price = state(tender.details)
    if price.get("ranked"):
        raise _conflict("The bids are ranked: re-open the prices to change them")
    previous = price["bids"].pop(str(bid_id), None)
    if previous is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This bid has no priced BOQ")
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
    return _state(price, bids)


@router.post("/{tender_id}/price/rank", response_model=PriceState)
async def rank_bids(tender_id: uuid.UUID, session: SessionDep, user: Officer) -> PriceState:
    tender = await _locked(session, user, tender_id)
    bids = await _bids(session, tender)
    price = state(tender.details)
    if blocker := _blocker(price, bids):
        raise _conflict(blocker)
    totals = {
        str(bid.id): Decimal(price["bids"][str(bid.id)]["total"])
        for bid, _ in bids
        if bid.status == BidStatus.QUALIFIED
    }
    ranks = rank(totals)
    price["ranked"] = ranked_entry(ranks, user.full_name)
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
            "order": [{"bid_id": r.bid_id, "rank": r.label, "total": str(r.total)} for r in ranks]
        },
    )
    await session.commit()
    return _state(price, bids)


@router.post("/{tender_id}/price/reopen", response_model=PriceState)
async def reopen_prices(
    tender_id: uuid.UUID, body: PriceReopen, session: SessionDep, user: Officer
) -> PriceState:
    tender = await _locked(session, user, tender_id)
    bids = await _bids(session, tender)
    price = state(tender.details)
    ranked = price.pop("ranked", None)
    if not ranked:
        raise _conflict("The bids are not ranked")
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
        after={"reason": body.reason},
    )
    await session.commit()
    return _state(price, bids)


@router.post(
    "/{tender_id}/price/comparative",
    response_class=Response,
    responses={200: {"content": {XLSX_TYPE: {}}}},
)
async def comparative_statement(
    tender_id: uuid.UUID, body: ComparativeCreate, session: SessionDep, user: Officer
) -> Response:
    tender = await get_tender_for(session, user, tender_id)
    bids = await _bids(session, tender)
    price = state(tender.details)
    ranks = ranked_of(price)
    if not ranks:
        raise _conflict("Rank the bids first")
    if _stale(price, bids):
        raise _conflict("The technical results changed after ranking: re-open and rank again")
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
        office=body.office,
        created_by=user.full_name,
        created_at=datetime.now(UTC),
        tender_title=tender.title,
        tender_id=tender.reference_no,
        authority=body.authority,
        items=items_of(price),
        bidders=bidders,
    )
    content = await asyncio.to_thread(build, data)
    record_audit(
        session,
        action="price.comparative_downloaded",
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        after={
            "order": [{"bid_id": r.bid_id, "rank": r.label, "total": str(r.total)} for r in ranks]
        },
    )
    await session.commit()
    filename = quote(f"Comparative-Statement-{tender.reference_no.replace('/', '-')}.xlsx")
    return Response(
        content=content,
        media_type=XLSX_TYPE,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
