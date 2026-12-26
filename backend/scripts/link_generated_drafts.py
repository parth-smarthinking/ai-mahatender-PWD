"""Add drafts generated before generated tenders existed to the Tenders section (run once).

    python scripts/link_generated_drafts.py

For every draft with a generated version and no tender yet: the newest version's files (the
final ones if it is approved) become the tender's documents, exactly as a new Generate would
do (app/modules/drafting/tender_link.py). Files are read from storage only to compute their
fingerprints; nothing is stored again. Safe to run again: linked drafts are skipped.
"""

import asyncio

from sqlalchemy import select

from app.core import db
from app.infrastructure.queue.celery_queue import CeleryJobQueue
from app.infrastructure.storage.s3 import get_storage
from app.models import TenderDraft, TenderDraftVersion, User
from app.modules.drafting.documents.template import load_tender_template
from app.modules.drafting.tender_link import link_tender, tender_of, tender_problem


async def main() -> None:
    storage = get_storage()
    jobs = []
    async with db.get_session_factory()() as session:
        for draft in await session.scalars(select(TenderDraft)):
            version = await session.scalar(
                select(TenderDraftVersion)
                .where(TenderDraftVersion.draft_id == draft.id)
                .order_by(TenderDraftVersion.number.desc())
                .limit(1)
            )
            if version is None or await tender_of(session, draft) is not None:
                continue
            problem = await tender_problem(session, draft, version)
            if problem:
                print(f"skipped draft {draft.id}: {problem}")
                continue
            template = load_tender_template(draft.template_key)
            actor = (
                await session.get(User, version.created_by_id) if version.created_by_id else None
            )
            if template is None or actor is None:
                print(f"skipped draft {draft.id}: template or author not found")
                continue
            final = version.final_files is not None
            keys = version.final_files if final else version.preview_files
            assert keys is not None
            files = {doc: await asyncio.to_thread(storage.read, key) for doc, key in keys.items()}
            jobs += await link_tender(
                session, draft, version, template, files, keys, actor, final=final
            )
            print(f"draft {draft.id}: added to Tenders (version {version.number})")
        await session.commit()
    queue = CeleryJobQueue()
    for job_id in jobs:
        queue.enqueue(job_id)
    print(f"done, {len(jobs)} documents queued for reading")


asyncio.run(main())
