"""Creating, publishing and listing tenders."""

import uuid

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import BadRequest, Conflict, Invalid
from app.models import Tender, TenderStatus, User, UserRole
from app.modules.tenders.regions import region_codes
from app.modules.tenders.schemas import (
    TenderCreate,
    TenderRegion,
)
from app.services.access import get_tender_for
from app.services.audit import record_audit


async def create_tender(body: TenderCreate, session: AsyncSession, user: User) -> Tender:
    tender = await _new_tender(session, body, user)
    await session.commit()
    await session.refresh(tender)
    return tender


async def _new_tender(session: AsyncSession, body: TenderCreate, user: User) -> Tender:
    """Add a tender (not committed): the officer's own department; a new reference only."""
    if user.role is UserRole.ADMIN:
        department_id = body.department_id
        if department_id is None:
            raise Invalid("department_id is required")
    else:
        if user.department_id is None:
            raise BadRequest("Your account has no department")
        department_id = user.department_id  # officers can't create for another department

    _check_region(body.region)
    if await session.scalar(select(Tender.id).where(same_reference(body.reference_no))):
        raise Conflict("A tender with this reference exists")

    tender = Tender(**body.model_dump(exclude={"department_id"}), department_id=department_id)
    session.add(tender)
    try:
        await session.flush()
    except IntegrityError:  # saved by someone else since the check above
        await session.rollback()
        raise Conflict("A tender with this reference exists") from None
    record_audit(
        session,
        action="tender.created",
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        after={"reference_no": tender.reference_no, "estimated_cost": str(tender.estimated_cost)},
    )
    return tender


def same_reference(reference: str) -> ColumnElement[bool]:
    """ "abc/12" and "ABC/12" are the same tender."""
    return func.lower(Tender.reference_no) == " ".join(reference.split())[:100].lower()


def _check_region(region: str | None) -> None:
    if region is not None and region not in region_codes():
        raise Invalid(f"Unknown region '{region}'")


async def list_tenders(
    session: AsyncSession,
    user: User,
    work_category: str | None = None,
    tender_status: TenderStatus | None = None,
) -> list[Tender]:
    query = select(Tender).order_by(Tender.created_at.desc())
    if user.role is not UserRole.ADMIN:
        query = query.where(Tender.department_id == user.department_id)
    if work_category:
        query = query.where(Tender.work_category == work_category)
    if tender_status:
        query = query.where(Tender.status == tender_status)
    return list(await session.scalars(query))


async def set_tender_region(
    tender_id: uuid.UUID, body: TenderRegion, session: AsyncSession, user: User
) -> Tender:
    """Set or change the tender's PWD region (None clears it). Recorded in the audit log."""
    tender = await get_tender_for(session, user, tender_id)
    _check_region(body.region)
    before = tender.region
    tender.region = body.region
    record_audit(
        session, action="tender.region_changed", entity_type="tender", entity_id=tender.id,
        actor=user, before={"region": before}, after={"region": body.region},
    )  # fmt: skip
    await session.commit()
    await session.refresh(tender)
    return tender


async def publish_tender(tender_id: uuid.UUID, session: AsyncSession, user: User) -> Tender:
    """Draft -> published: from now on bidders can see it and run pre-checks against it."""
    tender = await get_tender_for(session, user, tender_id)
    if tender.status is not TenderStatus.DRAFT:
        raise Conflict(f"Tender is already {tender.status.value}")
    tender.status = TenderStatus.PUBLISHED
    record_audit(
        session,
        action="tender.published",
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        before={"status": "draft"},
        after={"status": "published"},
    )
    await session.commit()
    await session.refresh(tender)
    return tender
