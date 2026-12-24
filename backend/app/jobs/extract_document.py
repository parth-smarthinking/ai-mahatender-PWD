"""Second job on every readable upload: classify it and extract its facts with evidence.

Result lands in `document.extracted` (see app/ai/extract.py for the shape). If the upload
had no type label, the classifier's answer becomes `document.doc_type`.
"""

import asyncio
import uuid
from dataclasses import replace
from typing import Any

from app.ai.doc_types import load_document_types
from app.ai.extract import extract_document
from app.ai.pages import pages_to_read, read_pages
from app.core.config import get_settings
from app.jobs.context import JobContext
from app.jobs.inspect_document import load_verified
from app.jobs.read_page_words import read_words_after
from app.models import Document, DocumentStatus
from app.services.amounts import correct_amounts
from app.services.reuse import KEY, REUSED, extraction_key, reused_extraction


async def extract_document_job(ctx: JobContext) -> dict[str, Any]:
    document = await ctx.session.get(Document, uuid.UUID(ctx.job.payload["document_id"]))
    llm = ctx.llm if document is None else ctx.llm_for(document)
    if llm is None:
        if document is not None and "ai_status" in document.quality:
            document.quality = {**document.quality, "ai_status": "skipped"}
        return {"skipped": "AI is off for this file"}

    settings = get_settings()
    document, data = await load_verified(ctx)
    force_label = bool(ctx.job.payload.get("force_label"))
    key = extraction_key(document, force_label)
    reused = await reused_extraction(ctx.session, document, key)  # the same file, read before
    if reused is not None:
        _save(document, reused)
        await read_words_after(ctx, document)
        return {"doc_type": reused["doc_type"], "reused_from": reused[REUSED]}
    first = document.page_from or 1
    last = document.page_to or int(document.quality.get("pages") or 0) or first
    chosen = await _pages_to_read(ctx, document, data, first, last, settings.ai_max_pages)
    # Rendering pages is CPU work: keep it off the event loop.
    pages = await asyncio.to_thread(
        read_pages,
        data,
        document.content_type,
        settings.ai_max_pages,
        first=first,
        last=document.page_to,
        only=chosen,
    )
    # The AI counts from 1; code adds where the document starts inside a merged file.
    before = first - 1
    pages = [replace(page, number=page.number - before) for page in pages]
    sent = {page.number for page in pages}
    ctx.job.progress = 20
    await ctx.session.commit()

    extraction = await extract_document(
        llm,
        pages,
        load_document_types(),
        label=document.doc_type,
        low_confidence=settings.ai_low_confidence,
        hard_model=settings.ai_model_second_reading if settings.ai_read_twice else None,
        force_label=force_label,
    )

    for fact in extraction.fields.values():
        page = fact.get("page")
        if len(pages) == 1:
            page = pages[0].number
        known = isinstance(page, int) and page in sent  # a long document's pages have gaps
        fact["page"] = int(page or 0) + before if known else None
    extraction.pages = [{**p, "number": p["number"] + before} for p in extraction.pages]
    _save(document, {**extraction.as_json(), KEY: key})
    await read_words_after(ctx, document)
    return {
        "doc_type": extraction.doc_type,
        "fields": len(extraction.fields),
        "low_confidence_fields": extraction.low_confidence_fields,
        "issues": len(extraction.issues),
        "input_tokens": extraction.input_tokens,
        "output_tokens": extraction.output_tokens,
    }


async def _pages_to_read(
    ctx: JobContext, document: Document, data: bytes, first: int, last: int, limit: int
) -> set[int] | None:
    """The pages of a long PDF document to read for its facts (pages_to_read), judged with the
    page notes of its file if they are current. None: read from the start."""
    if document.content_type != "application/pdf" or last - first + 1 <= limit:
        return None
    file = await ctx.session.get(Document, document.part_of) if document.part_of else document
    notes = None
    if file is not None:
        await ctx.session.refresh(file, ["page_notes"])
        saved = file.page_notes or {}
        notes = saved.get("pages") if saved.get("sha256") == file.sha256 else None
    doc_type = load_document_types().get(document.doc_type or "")
    words = doc_type.wanted_words() if doc_type else []
    return await asyncio.to_thread(pages_to_read, data, first, last, limit, words, notes)


def _save(document: Document, extracted: dict[str, Any]) -> None:
    document.extracted = correct_amounts(extracted)
    document.quality = {**document.quality, "ai_status": "done"}
    if document.doc_type is None and extracted["doc_type"] != "other":
        document.doc_type = extracted["doc_type"]
    document.status = DocumentStatus.PROCESSED
