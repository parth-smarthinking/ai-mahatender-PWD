"""Job "document.find_parts": what is in this bidder's file?

A file without a type gets its type, or (if it holds many documents) its documents, from what
the AI found, marked "identified by AI" until the officer confirms or corrects it. If the
officer already chose something, the finding is kept only as a suggestion."""

import uuid
from typing import Any

from app.ai.doc_types import load_document_types
from app.ai.find_parts import (
    NOTHING,
    OTHER,
    Progress,
    find_parts,
    found_again,
    page_notes,
    type_list,
)
from app.ai.llm import LLMClient
from app.ai.pages import stream_pages
from app.core.config import get_settings
from app.jobs.context import JobContext
from app.jobs.inspect_document import read_stored
from app.jobs.read_page_words import read_words_after
from app.models import Bid, BidStatus, Document
from app.schemas.verification import TECHNICAL_TYPES
from app.services.audit import record_audit
from app.services.document_parts import BY_AI, MERGED, new_part, read_with_ai
from app.services.reuse import KEY, REUSED, notes_key, reused_notes

OPEN = (
    BidStatus.SUBMITTED,
    BidStatus.UNDER_EVALUATION,
    BidStatus.CLARIFICATION_REQUESTED,
    BidStatus.SHORTFALL,
)


async def read_notes(
    ctx: JobContext,
    document: Document,
    llm: LLMClient,
    types: dict[str, str],
    key: str,
    progress: Progress | None = None,
) -> dict[str, Any]:
    """Every page of the file labelled and noted by the AI, as kept in `page_notes`."""
    data = await read_stored(ctx, document)
    limit = get_settings().ai_bidder_max_pages
    # Labelling starts with the first pages while the rest are still being drawn.
    pages = stream_pages(data, document.content_type, limit, show_garbled=True, show_pictures=True)
    found = await find_parts(llm, pages, types, progress)
    total = document.quality.get("pages") or found.read
    return {**page_notes(found, document.sha256, total, read=found.read), KEY: key}


async def find_parts_job(ctx: JobContext) -> dict[str, Any]:
    document = await ctx.session.get(Document, uuid.UUID(ctx.job.payload["document_id"]))
    if document is None:
        raise LookupError("document no longer exists")
    llm = ctx.llm_for(document)
    if llm is None:
        document.quality = {**document.quality, "parts_status": "skipped"}
        return {"skipped": "AI is off for this file"}
    document.quality = {**document.quality, "parts_status": "reading"}
    await ctx.session.commit()
    names = {t.id: t.label for t in load_document_types().values()}
    types = type_list(names, set(TECHNICAL_TYPES))
    key = notes_key(document, types)
    notes = await reused_notes(ctx.session, document, key)  # the same file, read before
    if notes is None:
        total = int(document.quality.get("pages") or 1)

        async def progress(labels: dict[int, dict[str, Any]], read: int) -> None:
            first: dict[str, int] = {}  # each kind of document seen so far -> its first page
            for number, label in sorted(labels.items()):
                if label["doc_type"] not in (NOTHING, OTHER):
                    first.setdefault(label["doc_type"], number)
            found = [{"doc_type": kind, "page": page} for kind, page in first.items()]
            await ctx.show(90 * read // total, {"pages_read": read, "found": found})

        notes = await read_notes(ctx, document, llm, types, key, progress)
    found = found_again(notes)
    unread = notes["unlabelled"]
    document.page_notes = notes
    await ctx.session.commit()  # paid for: keep it whatever happens next
    # The same order of locks as the officer's requests: the bid, then the file.
    bid = await ctx.session.get(Bid, document.bid_id, with_for_update=True, populate_existing=True)
    await ctx.session.refresh(document, with_for_update=True)
    document.quality = {
        **document.quality,
        "parts_status": "done",
        "found_parts": found.parts,
        "unread_pages": unread,
        "found_job": str(ctx.job.id),
    }
    if bid is not None and (bid.ai_check or {}).get("status") == "done":
        # Read again: the comparison was made with the old notes, so the next check repeats it
        bid.ai_check = {**(bid.ai_check or {}), "status": "outdated"}
        bid.verification_dirty = True
    reused = {"reused_from": notes[REUSED]} if REUSED in notes else {}
    if bid is None or bid.status not in OPEN or document.doc_type is not None or not found.parts:
        return {"parts": len(found.parts), "unread": len(unread), **reused}

    document.quality = {**document.quality, BY_AI: True}
    files = [document]
    if len(found.parts) == 1:
        document.doc_type = found.parts[0]["doc_type"]
    else:
        document.doc_type = MERGED
        files = [
            new_part(document, part["doc_type"], part["page_from"], part["page_to"])
            for part in found.parts
        ]
        ctx.session.add_all(files)
    known = load_document_types()
    for file in files:
        if file.doc_type in known:
            ctx.follow_ups.append(read_with_ai(ctx.session, file).id)
    await read_words_after(ctx, document)
    bid.verification_dirty = True
    record_audit(
        ctx.session,
        action="document.identified_by_ai",
        entity_type="document",
        entity_id=document.id,
        after={"parts": found.parts, "unread_pages": unread},
    )
    return {"parts": len(found.parts), "unread": len(unread), **reused}
