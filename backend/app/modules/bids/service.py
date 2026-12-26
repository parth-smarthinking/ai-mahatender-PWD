"""Registering bids and their official identifiers."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.problems import Conflict
from app.models import Bid, Company, User
from app.modules.bids.schemas import BidCreate, BidIdentification
from app.modules.tenders.locking import lock_tender
from app.services.access import get_bid_for, get_tender_for
from app.services.audit import record_audit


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
