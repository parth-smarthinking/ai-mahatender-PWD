"""Correct the slipped amounts in files read before the check existed (run once).

    python -m app.correct_amounts            shows what would change
    python -m app.correct_amounts --apply    saves it

New files are corrected while they are read (app/services/amounts.py). Each change is in the
audit log, and a bidder whose amount changed must be verified again.
"""

import argparse
import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import dispose_engine, get_session_factory
from app.models import Bid, Document
from app.services.amounts import CORRECTED, correct_amounts
from app.services.audit import record_audit


async def correct_stored(session: AsyncSession) -> list[str]:
    """Correct every saved reading in the session; the caller commits."""
    changes = []
    for document in await session.scalars(select(Document).order_by(Document.created_at)):
        old = document.extracted or {}
        new = correct_amounts(old)
        if new is old:
            continue
        document.extracted = new
        names = [n for n, f in new["fields"].items() if f != old["fields"][n]]
        record_audit(
            session,
            action="document.amounts_corrected",
            entity_type="document",
            entity_id=document.id,
            before={n: new["fields"][n][CORRECTED] for n in names},
            after={n: new["fields"][n]["value"] for n in names},
        )
        bid = await session.get(Bid, document.bid_id) if document.bid_id else None
        if bid is not None:
            bid.verification_dirty = True
        added = new["issues"][len(old.get("issues") or []) :]
        changes += [f"{document.original_filename}: {note}" for note in added]
    return changes


async def main() -> None:
    parser = argparse.ArgumentParser(description="Correct slipped amounts in saved readings")
    parser.add_argument("--apply", action="store_true", help="save the corrections")
    apply = parser.parse_args().apply
    try:
        async with get_session_factory()() as session:
            changes = await correct_stored(session)
            for line in changes:
                print(line)
            print(f"{len(changes)} amounts", "corrected" if apply else "to correct (--apply saves)")
            await (session.commit() if apply else session.rollback())
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
