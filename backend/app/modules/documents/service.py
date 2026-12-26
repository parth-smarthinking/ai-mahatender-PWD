"""The files of a tender and its bids: uploading, naming, splitting, reviewing, deleting."""

import asyncio
import logging
import uuid

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import Conflict, Invalid, NotFound
from app.criteria.doc_types import load_document_types
from app.infrastructure.ai.llm import LLMClient
from app.infrastructure.storage.s3 import Storage, is_draft_file
from app.models import Bid, BidStatus, Document, DocumentStatus, Job, User
from app.modules.checklists import ahead as checklist_ahead
from app.modules.documents.fact_schemas import TECHNICAL_TYPES, DocumentType, ReviewedFacts
from app.modules.documents.parts import (
    FIND_KIND,
    MERGED,
    SOURCE_TYPES,
    new_part,
    part_key,
    parts_of,
    read_with_ai,
    seen_by_officer,
)
from app.modules.documents.reuse import keep_readings
from app.modules.documents.schemas import DocumentParts, DocumentUploaded
from app.modules.documents.upload import is_pending, store_upload
from app.modules.documents.validation import PDF, XLS, XLSX
from app.modules.jobs.service import JobQueue, is_running, new_job
from app.modules.tenders.locking import lock_tender
from app.services.access import get_bid_for, get_tender_for
from app.services.audit import record_audit

log = logging.getLogger(__name__)

DELETABLE = {
    BidStatus.SUBMITTED,
    BidStatus.UNDER_EVALUATION,
    BidStatus.CLARIFICATION_REQUESTED,
    BidStatus.SHORTFALL,
}


# A bidder's file may also be one of these: the priced BOQ, or a file nobody could name
OTHERS = ("boq_quoted", "boq", "other", MERGED)


async def upload_tender_document(
    tender_id: uuid.UUID,
    session: AsyncSession,
    storage: Storage,
    queue: JobQueue,
    user: User,
    file: UploadFile,
    doc_type: str | None = None,
) -> DocumentUploaded:
    tender = await get_tender_for(session, user, tender_id)
    if doc_type in SOURCE_TYPES:
        await lock_tender(session, tender)
    return await store_upload(
        session=session,
        storage=storage,
        queue=queue,
        user=user,
        tender=tender,
        bid=None,
        file=file,
        doc_type=doc_type,
    )


async def upload_bid_document(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: AsyncSession,
    storage: Storage,
    queue: JobQueue,
    user: User,
    tender_llm: LLMClient | None,
    file: UploadFile,
    doc_type: str | None = None,
) -> DocumentUploaded:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    if doc_type is not None and doc_type not in {*load_document_types(), *TECHNICAL_TYPES, *OTHERS}:
        raise Invalid(f"Unknown document type '{doc_type}'")
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    await session.refresh(bid, with_for_update=True)
    if bid.status is BidStatus.WITHDRAWN:
        raise Conflict("This bid was withdrawn")
    stored = await store_upload(
        session=session,
        storage=storage,
        queue=queue,
        user=user,
        tender=tender,
        bid=bid,
        file=file,
        doc_type=doc_type,
    )
    # The checklist comes next: read the tender notice for it while the files are processed.
    if tender_llm is not None and (job := await checklist_ahead.start(session, tender)):
        await session.commit()
        queue.enqueue(job.id)
    return stored


async def review_document(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    body: ReviewedFacts,
    session: AsyncSession,
    user: User,
) -> Document:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if bid.status is BidStatus.WITHDRAWN:
        raise Conflict("This bid was withdrawn")
    document = await session.get(Document, document_id)
    if document is None or document.bid_id != bid.id or document.tender_id != tender_id:
        raise NotFound("Bid document not found")
    if document.status is not DocumentStatus.PROCESSED:
        raise Conflict("The file must pass inspection first")
    if body.page and body.page > (document.quality.get("pages") or 1):
        raise Invalid("Page is outside the file")
    try:
        fields = body.fields_for(document.doc_type)
    except ValueError as exc:
        raise Invalid(str(exc)) from None
    old = document.reviewed_facts
    # Answers add up: answering one more question keeps the earlier answers.
    reviewed = {
        "page": body.page or old.get("page"),
        "fields": {**(old.get("fields") or {}), **fields},
    }
    if reviewed != old:
        document.reviewed_facts = reviewed
        bid.verification_dirty = True
        record_audit(
            session,
            action="document.facts_reviewed",
            entity_type="document",
            entity_id=document.id,
            actor=user,
            before=old,
            after=reviewed,
        )
        await session.commit()
    return document


async def set_document_type(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    body: DocumentType,
    session: AsyncSession,
    user: User,
    queue: JobQueue,
    llm: LLMClient | None,
) -> Document:
    """The officer says what kind of document a file is. If the AI read it as something else,
    it reads the file again as this type."""
    if body.doc_type not in set(load_document_types()) | TECHNICAL_TYPES:
        raise Invalid("Unknown document type")
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if bid.status is BidStatus.WITHDRAWN:
        raise Conflict("This bid was withdrawn")
    document = await session.get(Document, document_id, with_for_update=True)
    if document is None or document.bid_id != bid.id or document.tender_id != tender_id:
        raise NotFound("Bid document not found")
    if is_pending(document):
        raise Conflict("Wait until the file has been checked")
    if document.doc_type == MERGED:
        raise Conflict("This file is split into documents")
    if document.doc_type == body.doc_type:
        return document
    before = document.doc_type
    document.doc_type = body.doc_type
    seen_by_officer(document)
    document.reviewed_facts = {}  # the answers were about another kind of document
    bid.verification_dirty = True
    job = None
    if (
        llm is not None
        and document.quality.get("readable")
        and body.doc_type in load_document_types()
        and (document.extracted or {}).get("doc_type") != body.doc_type
        and document.content_type not in (XLS.content_type, XLSX.content_type)
    ):
        job = read_with_ai(session, document)
    record_audit(
        session,
        action="document.type_set",
        entity_type="document",
        entity_id=document.id,
        actor=user,
        before={"doc_type": before},
        after={"doc_type": body.doc_type},
    )
    await session.commit()
    await session.refresh(document)
    if job is not None:
        queue.enqueue(job.id)
    return document


async def set_document_parts(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    body: DocumentParts,
    session: AsyncSession,
    user: User,
    queue: JobQueue,
    llm: LLMClient | None,
) -> list[Document]:
    """The officer says which pages of an uploaded PDF are which document. A document whose
    type and pages stay the same keeps what was read and answered about it."""
    bid, document = await _merged_candidate(session, user, tender_id, bid_id, document_id)
    total = document.quality["pages"]
    known = set(load_document_types()) | TECHNICAL_TYPES
    for part in body.parts:
        if part.doc_type not in known:
            raise Invalid("Unknown document type")
        if not part.page_from <= part.page_to <= total:
            raise Invalid(
                f"Pages {part.page_from}-{part.page_to} are not in the file (1-{total})",
            )
    wanted = [part_key(p.doc_type, p.page_from, p.page_to) for p in body.parts]
    if len(set(wanted)) != len(wanted):
        raise Invalid("The same document twice")

    old = await parts_of(session, document)
    before = [part_key(p.doc_type, p.page_from, p.page_to) for p in old]
    kept = [p for p, key in zip(old, before, strict=True) if key in wanted]
    kept_keys = {part_key(p.doc_type, p.page_from, p.page_to) for p in kept}
    jobs = []
    for row in old:
        if row not in kept:
            await session.delete(row)
    for doc_type, page_from, page_to in wanted:
        if (doc_type, page_from, page_to) in kept_keys:
            continue
        row = new_part(document, doc_type, page_from, page_to)
        session.add(row)
        if llm is not None and doc_type in load_document_types():
            jobs.append(read_with_ai(session, row))
    seen_by_officer(document)
    if body.parts:
        document.doc_type = MERGED
        document.reviewed_facts = {}
    elif document.doc_type == MERGED:
        document.doc_type = None
    if set(before) != set(wanted):
        bid.verification_dirty = True
        record_audit(
            session,
            action="document.parts_set",
            entity_type="document",
            entity_id=document.id,
            actor=user,
            before={"parts": before},
            after={"parts": wanted},
        )
    await session.commit()
    for job in jobs:
        queue.enqueue(job.id)
    return await parts_of(session, document)


async def find_document_parts(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    session: AsyncSession,
    user: User,
    queue: JobQueue,
    llm: LLMClient | None,
) -> Document:
    """The AI looks for the documents in this file again, in the background."""
    _, document = await _merged_candidate(session, user, tender_id, bid_id, document_id)
    if llm is None:
        raise Conflict("AI is off for bidder files")
    if document.quality.get("parts_status") in ("queued", "reading"):
        job = await session.get(Job, uuid.UUID(document.quality["parts_job"]))
        if is_running(job):
            return document
    job = new_job(session, FIND_KIND, {"document_id": str(document.id)})
    document.quality = {
        **document.quality,
        "parts_status": "queued",
        "parts_job": str(job.id),
    }
    record_audit(
        session,
        action="document.parts_requested",
        entity_type="document",
        entity_id=document.id,
        actor=user,
    )
    await session.commit()
    await session.refresh(document)
    queue.enqueue(job.id)
    return document


async def _merged_candidate(
    session: AsyncSession,
    user: User,
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
) -> tuple[Bid, Document]:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if bid.status is BidStatus.WITHDRAWN:
        raise Conflict("This bid was withdrawn")
    document = await session.get(Document, document_id, with_for_update=True)
    if document is None or document.bid_id != bid.id or document.tender_id != tender_id:
        raise NotFound("Bid document not found")
    if document.part_of is not None or document.content_type != PDF.content_type:
        raise Conflict("Choose an uploaded PDF")
    if is_pending(document):
        raise Conflict("Wait until the file has been checked")
    if not document.quality.get("readable") or not document.quality.get("pages"):
        raise Conflict("This PDF can't be opened")
    return bid, document


async def delete_bid_document(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    session: AsyncSession,
    storage: Storage,
    user: User,
) -> None:
    """Remove a file uploaded by mistake, with the documents inside it. Not once the bidder's
    result is final. The audit log keeps its name and fingerprint, and what the AI read in it
    is kept for when the same file is uploaded again."""
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if bid.status not in DELETABLE:
        raise Conflict(f"This bid is already {bid.status.value}")
    document = await session.get(Document, document_id, with_for_update=True)
    if document is None or document.bid_id != bid.id or document.tender_id != tender_id:
        raise NotFound("Bid document not found")
    if document.part_of is not None:
        raise Conflict("Change the pages of the merged file")
    key = document.storage_key
    inside = await parts_of(session, document)
    record_audit(
        session,
        action="document.deleted",
        entity_type="document",
        entity_id=document.id,
        actor=user,
        before={
            "bid_id": str(bid.id),
            "filename": document.original_filename,
            "sha256": document.sha256,
            "doc_type": document.doc_type,
            "parts": [part_key(p.doc_type, p.page_from, p.page_to) for p in inside],
        },
    )
    await keep_readings(session, [document, *inside])  # the same file may be uploaded again
    await session.delete(document)  # the database deletes the parts with it
    bid.verification_dirty = True
    await session.commit()
    if is_draft_file(key):
        return  # the file belongs to a tender draft (Create tender): it stays for the draft
    try:
        await asyncio.to_thread(storage.delete, key)
    except Exception:  # the file is already gone for everyone; only its bytes are left over
        log.exception("could not delete stored file %s", key)


async def list_documents(
    tender_id: uuid.UUID, session: AsyncSession, user: User, bid_id: uuid.UUID | None = None
) -> list[Document]:
    tender = await get_tender_for(session, user, tender_id)
    query = (
        select(Document)
        # bidders' private pre-check files never appear in the officer's lists
        .where(Document.tender_id == tender.id, Document.precheck_id.is_(None))
        .order_by(Document.created_at, Document.page_from.nulls_first(), Document.id)
    )
    if bid_id is not None:
        query = query.where(Document.bid_id == bid_id)
    return list(await session.scalars(query))
