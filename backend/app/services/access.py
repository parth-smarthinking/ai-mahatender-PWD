"""Who may see which tender.

Rule for the pilot: admins see everything; everyone else sees only tenders of their own
department. Every endpoint that takes a tender, bid or document id goes through these
helpers. Forgetting this check is a classic bug ("IDOR": change the id in the URL, see
someone else's data), so it lives in one place instead of in each route.

A tender you may not see answers 404, not 403: we don't even confirm that it exists.
"""

import uuid

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Bid, Document, Tender, User, UserRole


def can_access_department(user: User, department_id: uuid.UUID) -> bool:
    return user.role is UserRole.ADMIN or user.department_id == department_id


def _not_found(what: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"{what} not found")


async def get_tender_for(session: AsyncSession, user: User, tender_id: uuid.UUID) -> Tender:
    tender = await session.get(Tender, tender_id)
    if tender is None or not can_access_department(user, tender.department_id):
        raise _not_found("Tender")
    return tender


async def get_bid_for(
    session: AsyncSession, user: User, tender_id: uuid.UUID, bid_id: uuid.UUID
) -> Bid:
    tender = await get_tender_for(session, user, tender_id)
    bid = await session.get(Bid, bid_id)
    if bid is None or bid.tender_id != tender.id:  # the bid must belong to *this* tender
        raise _not_found("Bid")
    return bid


async def get_document_for(session: AsyncSession, user: User, document_id: uuid.UUID) -> Document:
    document = await session.get(Document, document_id)
    # A bidder's pre-check file is private to the bidder: staff are told it doesn't exist.
    if document is None or document.precheck_id is not None:
        raise _not_found("Document")
    await get_tender_for(session, user, document.tender_id)  # same rule, via its tender
    return document
