"""The confirmed versions of a tender's checklist: who confirmed each, when, from which papers.
Reads only."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import TenderChecklist, User
from app.modules.checklists.schemas import ChecklistVersion
from app.services.access import get_tender_for


async def versions(
    tender_id: uuid.UUID, session: AsyncSession, user: User
) -> list[ChecklistVersion]:
    """The newest first. Empty until a checklist is confirmed."""
    tender = await get_tender_for(session, user, tender_id)
    rows = await session.execute(
        select(TenderChecklist, User.full_name)
        .outerjoin(User, User.id == TenderChecklist.confirmed_by_id)
        .where(TenderChecklist.tender_id == tender.id)
        .order_by(TenderChecklist.version.desc())
    )
    return [
        ChecklistVersion(
            version=checklist.version,
            confirmed_at=checklist.confirmed_at,
            confirmed_by=name,
            sources=[str(source.get("filename")) for source in checklist.sources],
            in_force=checklist.superseded_at is None,
        )
        for checklist, name in rows
    ]
