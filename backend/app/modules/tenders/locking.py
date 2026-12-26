"""The lock that every change to a tender, its checklist, bids or prices takes first."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Tender


async def lock_tender(session: AsyncSession, tender: Tender) -> None:
    """One change to a tender at a time, until the caller commits; reloads its values."""
    await session.execute(
        select(Tender)
        .where(Tender.id == tender.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
