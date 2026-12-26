"""First job on every upload: is this file usable?

For a PDF it answers: can it be opened, is it password-locked, how many pages, and does it
contain real text or only scanned images (then step 5 must run OCR). It also re-checks the
SHA-256 fingerprint, proving the stored file is exactly the one that was uploaded.

Results go into `document.quality`, which officers will see as early warnings
("page 3 unreadable", "password protected") long before the evaluation runs.
"""

import asyncio
import hashlib
import io
import uuid
from typing import Any

from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.models import Document, DocumentStatus
from app.modules.documents.parts import FIND_KIND
from app.modules.documents.validation import XLS, XLSX
from app.modules.jobs.context import JobContext
from app.pipelines import pages as _pages  # noqa: F401  # sets how big a picture may be

# The tender's own papers: read when the checklist is made, not as bidder certificates.
TENDER_FILES = ("nit", "dtp", "corrigendum", "boq")
TEXT_SAMPLE_PAGES = 3  # enough to tell typed PDFs from scanned ones


def inspect_bytes(data: bytes, content_type: str) -> dict[str, Any]:
    if content_type.startswith("image/"):
        try:
            with Image.open(io.BytesIO(data)) as picture:
                picture.load()  # a cut-off file opens, but its picture can't be drawn
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
            return {"readable": False, "problem": "corrupt", "detail": str(exc)[:300]}
    if content_type != "application/pdf":
        # Images always need OCR; Excel files are read directly in later steps.
        return {"readable": True, "needs_ocr": content_type.startswith("image/")}
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            return {"readable": False, "problem": "password_protected"}
        pages = len(reader.pages)
        sample = (
            reader.pages[i].extract_text() or "" for i in range(min(pages, TEXT_SAMPLE_PAGES))
        )
        has_text = any(text.strip() for text in sample)
    except (PdfReadError, ValueError, KeyError) as exc:
        return {"readable": False, "problem": "corrupt", "detail": str(exc)[:300]}
    return {"readable": True, "pages": pages, "needs_ocr": not has_text}


class StoredFileError(ValueError):
    """The stored bytes are not the ones that were uploaded."""


async def load_verified(ctx: JobContext) -> tuple[Document, bytes]:
    """The job's document and its bytes, after checking the fingerprint still matches."""
    document = await ctx.session.get(Document, uuid.UUID(ctx.job.payload["document_id"]))
    if document is None:
        raise LookupError("document no longer exists")
    if ctx.job.kind == "document.extract":
        document.quality = {**document.quality, "ai_status": "reading"}
    document.status = DocumentStatus.PROCESSING
    await ctx.session.commit()

    return document, await read_stored(ctx, document)


async def read_stored(ctx: JobContext, document: Document) -> bytes:
    data = await asyncio.to_thread(ctx.storage.read, document.storage_key)
    if hashlib.sha256(data).hexdigest() != document.sha256:
        raise StoredFileError("stored file does not match the uploaded fingerprint")
    return data


async def inspect_document(ctx: JobContext) -> dict[str, Any]:
    document, data = await load_verified(ctx)
    quality = await asyncio.to_thread(inspect_bytes, data, document.content_type)
    document.quality = quality
    # An unreadable file is a *result*, not a crash: the job succeeds and reports it.
    document.status = DocumentStatus.PROCESSED if quality["readable"] else DocumentStatus.FAILED

    # Next: read the facts out of it. Excel files (the quoted BOQ) are read directly by the
    # price analysis in a later step, so they don't go to the AI.
    if (
        quality["readable"]
        and not ctx.job.payload.get("no_ai")  # e.g. a shortfall upload: stored, not read
        and ctx.llm_for(document) is not None
        and document.doc_type not in TENDER_FILES
        and document.content_type not in (XLS.content_type, XLSX.content_type)
    ):
        payload = {"document_id": str(document.id)}
        if document.bid_id is not None and document.doc_type is None:
            # One file may hold many documents, so first: what is in it?
            job = ctx.start_after(FIND_KIND, payload)
            document.quality = {**quality, "parts_status": "queued", "parts_job": str(job.id)}
        else:
            ctx.start_after("document.extract", payload)
            document.quality = {**quality, "ai_status": "queued"}
    return quality
