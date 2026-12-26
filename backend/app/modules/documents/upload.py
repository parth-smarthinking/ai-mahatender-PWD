"""Storing an uploaded file: the same checks for officers and bidders.

1. check the file (type from its first bytes, size limit, SHA-256 fingerprint),
2. store the bytes under a key we choose,
3. save the document row, its inspection job and the audit entry in one transaction,
4. only then wake the worker.
"""

import asyncio
import re
import uuid

from fastapi import UploadFile
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.problems import Conflict, Invalid
from app.infrastructure.storage.s3 import Storage
from app.models import Bid, Document, DocumentStatus, Precheck, Tender, User
from app.modules.documents.schemas import DocumentRead, DocumentUploaded
from app.modules.documents.validation import UploadRejected, check_upload
from app.modules.jobs.service import JobQueue, new_job
from app.services.audit import record_audit

# \w has the Marathi letters but not their vowel signs (U+0900-097F has both).
_UNSAFE = re.compile(r"[^\w\u0900-\u097f.\- ()]+")


def clean_filename(name: str | None) -> str:
    """Keep the uploader's file name for display only (storage uses our own key). Drops any
    folder part like "../../" and odd characters."""
    base = (name or "upload").replace("\\", "/").rsplit("/", 1)[-1]
    return _UNSAFE.sub("_", base).strip(" .")[:200] or "upload"


def is_pending(document: Document) -> bool:
    """Still being checked or read in the background."""
    return document.status in (
        DocumentStatus.UPLOADED,
        DocumentStatus.PROCESSING,
    ) or document.quality.get("ai_status") in ("queued", "reading")


def pending() -> ColumnElement[bool]:
    """`is_pending`, for a query."""
    return or_(
        Document.status.in_((DocumentStatus.UPLOADED, DocumentStatus.PROCESSING)),
        func.coalesce(Document.quality["ai_status"].astext, "").in_(("queued", "reading")),
    )


async def _refuse_second_copy(session: AsyncSession, document: Document) -> None:
    """The same file, uploaded twice for the same purpose (a double click, or a file picked
    again), would be read and paid for twice. If its check or reading failed, it may be sent
    again: that is how to retry it."""
    owner = Bid if document.bid_id else Precheck if document.precheck_id else Tender
    owner_id = document.bid_id or document.precheck_id or document.tender_id
    # The lock makes two uploads at the same moment take turns.
    await session.execute(select(owner.id).where(owner.id == owner_id).with_for_update())
    same = await session.scalars(
        select(Document).where(
            Document.tender_id == document.tender_id,
            Document.bid_id.is_not_distinct_from(document.bid_id),
            Document.precheck_id.is_not_distinct_from(document.precheck_id),
            Document.doc_type.is_not_distinct_from(document.doc_type),
            Document.sha256 == document.sha256,
            Document.part_of.is_(None),
            Document.status != DocumentStatus.FAILED,
        )
    )
    for copy in same:
        if copy.quality.get("ai_status") not in ("failed", "skipped"):
            detail = f"This file is already here ({copy.original_filename})"
            raise Conflict(detail)


async def store_upload(
    *,
    session: AsyncSession,
    storage: Storage,
    queue: JobQueue,
    user: User,
    tender: Tender,
    bid: Bid | None,
    file: UploadFile,
    precheck: Precheck | None = None,
    doc_type: str | None,
    read_with_ai: bool = True,  # False: stored and checked only (shortfall uploads)
) -> DocumentUploaded:
    # 1. Check the file: type from its first bytes, size limit, SHA-256 fingerprint.
    settings = get_settings()
    limit_mb = settings.max_bidder_upload_mb if bid else settings.max_upload_mb
    max_bytes = limit_mb * 1024 * 1024
    filename = clean_filename(file.filename)
    try:
        checked = await asyncio.to_thread(
            check_upload,
            file.file,
            filename,
            max_bytes,
            allow_legacy_boq=bid is None and precheck is None and doc_type == "boq",
        )
    except UploadRejected as exc:
        raise Invalid(str(exc)) from None

    # 2. Store the bytes under a key *we* choose. If the database step below fails, we are
    #    left with an unused file in storage, which is harmless; the reverse order could leave
    #    a database row pointing at a file that doesn't exist.
    document_id = uuid.uuid4()
    if bid:
        folder = f"bids/{bid.id}"
    elif precheck:
        folder = f"prechecks/{precheck.id}"
    else:
        folder = "tender"
    key = f"tenders/{tender.id}/{folder}/{document_id}{checked.kind.extension}"
    await asyncio.to_thread(storage.put, key, file.file, checked.kind.content_type)

    # 3. Record the facts, the background job and the audit entry in ONE transaction.
    document = Document(
        id=document_id,
        tender_id=tender.id,
        bid_id=bid.id if bid else None,
        precheck_id=precheck.id if precheck else None,
        doc_type=doc_type,
        original_filename=filename,
        storage_key=key,
        content_type=checked.kind.content_type,
        size_bytes=checked.size_bytes,
        sha256=checked.sha256,
    )
    if read_with_ai:  # a reply to a shortfall may be a file sent before
        try:
            await _refuse_second_copy(session, document)
        except Conflict:
            await asyncio.to_thread(storage.delete, key)
            raise
    session.add(document)
    payload: dict[str, object] = {"document_id": str(document_id)}
    if not read_with_ai:
        payload["no_ai"] = True
    if bid is not None:
        bid.verification_dirty = True
    job = new_job(session, "document.inspect", payload)
    record_audit(
        session,
        action="document.uploaded",
        entity_type="document",
        entity_id=document_id,
        actor=user,
        after={
            "filename": filename,
            "sha256": checked.sha256,
            "bid_id": str(bid.id) if bid else None,
            "precheck_id": str(precheck.id) if precheck else None,
        },
    )
    await session.commit()
    await session.refresh(document)

    # 4. Only now wake the worker: the rows it will read are saved.
    queue.enqueue(job.id)
    return DocumentUploaded(document=DocumentRead.model_validate(document), job_id=job.id)
