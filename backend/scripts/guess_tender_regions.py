"""Give existing tenders their PWD region, guessed from their text (run once; no AI).

    python scripts/guess_tender_regions.py

For every tender with no region yet: its title, its details and the first pages of its own
papers (NIT, DTP, BOQ) are searched for district names (domain/regions.yaml). A tender whose
text names no district is left "not set" for the officer to choose. Safe to run again:
tenders that have a region are skipped. Each change is recorded in the audit log.
"""

import asyncio
import json

from sqlalchemy import select

from app.core import db
from app.infrastructure.storage.s3 import get_storage
from app.models import Document, Tender
from app.modules.documents.validation import PDF
from app.modules.tenders.regions import guess_region
from app.pipelines.pages import read_pages
from app.services.audit import record_audit

PAGES = 3  # the place of work is on the first pages


async def main() -> None:
    storage = get_storage()
    async with db.get_session_factory()() as session:
        tenders = list(await session.scalars(select(Tender).where(Tender.region.is_(None))))
        for tender in tenders:
            texts = [tender.title, json.dumps(tender.details or {}, ensure_ascii=False)]
            papers = await session.scalars(
                select(Document).where(
                    Document.tender_id == tender.id,
                    Document.bid_id.is_(None),
                    Document.precheck_id.is_(None),
                    Document.content_type == PDF.content_type,
                )
            )
            for paper in papers:
                try:
                    data = await asyncio.to_thread(storage.read, paper.storage_key)
                    pages = await asyncio.to_thread(read_pages, data, PDF.content_type, PAGES)
                    texts += [p.text for p in pages if p.text]
                except Exception as exc:  # a missing or unreadable file: use the rest
                    print(
                        f"  {tender.reference_no}: could not read {paper.original_filename} ({exc})"
                    )
            region = guess_region(*texts)
            if region is None:
                print(f"{tender.reference_no}: no district named, left not set")
                continue
            tender.region = region
            record_audit(
                session, action="tender.region_changed", entity_type="tender",
                entity_id=tender.id, before={"region": None},
                after={"region": region, "by": "guess_tender_regions.py"},
            )  # fmt: skip
            print(f"{tender.reference_no}: {region}")
        await session.commit()


if __name__ == "__main__":
    asyncio.run(main())
