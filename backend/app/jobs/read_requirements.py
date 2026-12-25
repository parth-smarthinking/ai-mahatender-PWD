"""Job "tender.requirements": the AI reads all of the tender's own papers and suggests the
checklist. The suggestions stay in the job's result. If the draft checklist is open already,
the clear ones are ticked on it; the officer picks from the rest (app/services/requirements.py)."""

import asyncio
import hashlib
import logging
import uuid
from dataclasses import asdict
from decimal import Decimal
from typing import Any

from app.ai.boq import excel_text, read_boq
from app.ai.pages import read_pages
from app.ai.tender_requirements import Reading, Source, read_requirements
from app.core.config import get_settings
from app.criteria.rules import rupees
from app.jobs.context import JobContext
from app.models import Document, DocumentStatus, Tender
from app.services import paper_values, requirements
from app.services.checklist_ahead import CHECKLIST_OPEN
from app.services.checklists import (
    active_checklist,
    boq_documents,
    draft_criteria,
    lock_tender,
    source_documents,
)

log = logging.getLogger(__name__)


async def read_requirements_job(ctx: JobContext) -> dict[str, Any]:
    if ctx.llm is None:
        raise RuntimeError("AI is disabled (AI_PROVIDER=disabled)")
    tender = await ctx.session.get(Tender, uuid.UUID(ctx.job.payload["tender_id"]))
    if tender is None:
        raise LookupError("tender no longer exists")
    limit = get_settings().ai_tender_max_pages
    sources = []
    unread = []
    documents = await source_documents(ctx.session, tender.id)
    changes = sorted(
        (d for d in documents if d.doc_type == "corrigendum"), key=lambda d: d.created_at
    )
    for document in documents:
        if document.status is not DocumentStatus.PROCESSED:
            unread.append(document.original_filename)
            continue
        data = await asyncio.to_thread(ctx.storage.read, document.storage_key)
        if hashlib.sha256(data).hexdigest() != document.sha256:
            raise ValueError(f"{document.original_filename} does not match its fingerprint")
        pages = await asyncio.to_thread(
            read_pages, data, document.content_type, limit + 1, show_garbled=True
        )
        if len(pages) > limit:
            unread.append(f"{document.original_filename} {limit + 1}+")
        sources.append(
            Source(
                str(document.id),
                document.original_filename,
                pages[:limit],
                changes.index(document) + 1 if document in changes else 0,
            )
        )
    if not any(source.pages for source in sources):
        raise ValueError("the tender has no readable PDF")

    saving = asyncio.Lock()  # parts finish at the same time; a session does one thing at a time

    async def progress(value: int) -> None:
        async with saving:
            ctx.job.progress = value
            await ctx.session.commit()

    await progress(5)
    # The last step is one short question that needs care, so the better model gets it.
    model = get_settings().ai_model_hard
    reading = await read_requirements(ctx.llm, sources, progress, model)
    reading.unread += unread
    for document in await boq_documents(ctx.session, tender.id):
        await _add_boq(ctx, tender, document, reading)
    result = asdict(reading)
    await lock_tender(ctx.session, tender)
    draft = await draft_criteria(ctx.session, tender)
    if (
        draft  # none yet: they are ticked when the officer opens the checklist
        and tender.status in CHECKLIST_OPEN
        and await active_checklist(ctx.session, tender.id) is None
        and await requirements.is_current(ctx.session, tender, ctx.job)
    ):
        # The same steps as when the checklist is opened after the reading (criteria/prepare),
        # so the checklist does not depend on which of the two was first.
        await requirements._drop_not_asked(ctx.session, tender, draft, result)
        result["auto_added"] = requirements.add_clear(ctx.session, tender, draft, ctx.job, result)
        await ctx.session.flush()
        draft = await draft_criteria(ctx.session, tender)
        await paper_values.fill_from_papers(ctx.session, ctx.storage, tender, draft, None)
    return result


async def _add_boq(ctx: JobContext, tender: Tender, document: Document, reading: Reading) -> None:
    assert ctx.llm is not None
    try:
        data = await asyncio.to_thread(ctx.storage.read, document.storage_key)
        if document.content_type == "application/pdf":
            limit = get_settings().ai_tender_max_pages
            pages = await asyncio.to_thread(read_pages, data, document.content_type, limit)
            text = "\n".join(page.text or "" for page in pages)
        else:
            text = await asyncio.to_thread(excel_text, data)
        if not text.strip():
            raise ValueError("no text in the BOQ")
        found, result = await read_boq(ctx.llm, text)
    except Exception:  # the checklist does not depend on it
        log.exception("could not read the BOQ %s", document.original_filename)
        reading.unread.append(document.original_filename)
        return
    reading.count(result)
    place = {"document_id": str(document.id), "filename": document.original_filename}
    reading.boq.append({**place, **found})
    total = found["total"]
    if total is not None and abs(Decimal(str(total)) - tender.estimated_cost) > 1:
        reading.conflicts.append(
            f"{document.original_filename} prints a total of {rupees(Decimal(str(total)))}, but "
            f"the tender's estimated cost is {rupees(tender.estimated_cost)}"
        )
