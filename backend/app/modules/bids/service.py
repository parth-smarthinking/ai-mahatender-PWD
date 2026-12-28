"""Registering bids, their official identifiers, and deleting them."""

import asyncio
import logging
import uuid

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.problems import Conflict
from app.infrastructure.storage.s3 import Storage, is_draft_file
from app.models import Bid, Company, Document, Precheck, User
from app.modules.bids.schemas import BidCreate, BidIdentification
from app.modules.documents.reuse import keep_readings
from app.modules.pricing.sheet import saved, state
from app.modules.tenders.locking import lock_tender
from app.services.access import get_bid_for, get_tender_for
from app.services.audit import record_audit

log = logging.getLogger(__name__)


async def create_bid(
    tender_id: uuid.UUID, body: BidCreate, session: AsyncSession, user: User
) -> Bid:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    if body.official_bid_id and await session.scalar(
        select(Bid.id).where(
            Bid.tender_id == tender.id,
            Bid.official_bid_id == body.official_bid_id,
        )
    ):
        raise Conflict("This official Bid ID already exists")
    if not body.official_bid_id and not body.company.pan:
        # Nothing but the name tells this bidder apart: the same name twice is a slip.
        same_name = select(Bid.id).join(Company, Bid.company_id == Company.id)
        if await session.scalar(
            same_name.where(
                Bid.tender_id == tender.id,
                func.lower(Company.name) == body.company.name.strip().lower(),
            ).limit(1)
        ):
            raise Conflict("This company already has a bid here")

    # The same firm bids on many tenders: reuse it when we know its PAN.
    company = None
    if body.company.pan:
        company = await session.scalar(select(Company).where(Company.pan == body.company.pan))
    if company is None:
        company = Company(**body.company.model_dump())
        try:
            async with session.begin_nested():
                session.add(company)
        except IntegrityError:  # the same firm was just added with a bid on another tender
            company = await session.scalar(select(Company).where(Company.pan == body.company.pan))
            if company is None:
                raise

    duplicate = await session.scalar(
        select(Bid.id).where(Bid.tender_id == tender.id, Bid.company_id == company.id)
    )
    if duplicate:
        raise Conflict("This company already has a bid here")

    bid = Bid(
        tender_id=tender.id,
        company=company,
        submitted_at=body.submitted_at,
        official_bid_id=body.official_bid_id,
    )
    session.add(bid)
    await session.flush()
    record_audit(
        session,
        action="bid.created",
        entity_type="bid",
        entity_id=bid.id,
        actor=user,
        after={
            "tender_id": str(tender.id),
            "company": company.name,
            "official_bid_id": bid.official_bid_id,
        },
    )
    await session.commit()
    await session.refresh(bid, attribute_names=["status", "created_at"])
    return bid


async def list_bids(tender_id: uuid.UUID, session: AsyncSession, user: User) -> list[Bid]:
    tender = await get_tender_for(session, user, tender_id)
    query = (
        select(Bid)
        .where(Bid.tender_id == tender.id)
        .options(selectinload(Bid.company))  # lazy="raise": we load companies explicitly
        .order_by(Bid.created_at)
    )
    return list(await session.scalars(query))


async def identify_bid(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: BidIdentification,
    session: AsyncSession,
    user: User,
) -> Bid:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if bid.official_bid_id not in (None, body.official_bid_id):
        raise Conflict("This bid already has an official ID")
    existing = await session.scalar(
        select(Bid.id).where(
            Bid.tender_id == tender.id,
            Bid.official_bid_id == body.official_bid_id,
            Bid.id != bid.id,
        )
    )
    if existing:
        raise Conflict("This official Bid ID already exists")
    if bid.official_bid_id is None:
        bid.official_bid_id = body.official_bid_id
        record_audit(
            session,
            action="bid.identified",
            entity_type="bid",
            entity_id=bid.id,
            actor=user,
            after={"official_bid_id": body.official_bid_id},
        )
        await session.commit()
    await session.refresh(bid, attribute_names=["company"])
    return bid


async def delete_bid(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: AsyncSession, storage: Storage, user: User
) -> None:
    """Remove a bidder from a tender with its files, checks, results and price. Not while the
    bids are ranked: the ranking would name a bidder that is gone. The audit log keeps who it
    was and its files' names and fingerprints."""
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    await session.refresh(bid, attribute_names=["company"])
    price = state(tender.details)
    if price.get("ranked"):
        raise Conflict("The bids are ranked: re-open the prices first, then delete the bidder")
    documents = list(await session.scalars(select(Document).where(Document.bid_id == bid.id)))
    uploads = [d for d in documents if d.part_of is None]  # a part shares its upload's file
    keys = [d.storage_key for d in uploads if not is_draft_file(d.storage_key)]
    quoted = price["bids"].pop(str(bid.id), None)
    if quoted is not None:
        if not price["bids"]:
            price["items"] = []  # the next BOQ uploaded sets the items again
        tender.details = saved(tender.details, price)
    company = bid.company
    record_audit(
        session,
        action="bid.deleted",
        entity_type="bid",
        entity_id=bid.id,
        actor=user,
        before={
            "tender_id": str(tender.id),
            "company": company.name,
            "official_bid_id": bid.official_bid_id,
            "status": bid.status.value,
            "price_total": quoted["total"] if quoted else None,
            "files": [{"filename": d.original_filename, "sha256": d.sha256} for d in uploads],
        },
    )
    await keep_readings(session, documents)  # the same files may be uploaded again
    await session.flush()
    # The database deletes what belongs to the bid with it
    await session.execute(delete(Bid).where(Bid.id == bid.id))
    await _forget_company(session, company)
    await session.commit()
    for key in keys:
        try:
            await asyncio.to_thread(storage.delete, key)
        except Exception:  # the bidder is already gone; only the file's bytes are left over
            log.exception("could not delete stored file %s", key)


async def _forget_company(session: AsyncSession, company: Company) -> None:
    """Delete the firm too if nothing else uses it: another bid, an account or a pre-check."""
    used = await session.scalar(
        select(
            or_(
                select(Bid.id).where(Bid.company_id == company.id).exists(),
                select(User.id).where(User.company_id == company.id).exists(),
                select(Precheck.id).where(Precheck.company_id == company.id).exists(),
            )
        )
    )
    if used:
        return
    try:
        async with session.begin_nested():
            await session.execute(delete(Company).where(Company.id == company.id))
    except IntegrityError:  # a bid on another tender has just started to use it
        log.info("company %s is in use again: kept", company.id)
