"""One uploaded PDF that holds many documents.

The uploaded file stays as it is. Each document inside it becomes its own row in `documents`
that points at the same stored file with a page range, so the rules, the AI and the officer's
answers treat it exactly like a file uploaded on its own.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document, DocumentStatus, Job
from app.modules.jobs.service import new_job

# The tender's own papers that its checklist is made from
SOURCE_TYPES = frozenset({"nit", "dtp", "corrigendum"})
MERGED = "merged_file"  # doc_type of the uploaded file itself; no check ever asks for it
FIND_KIND = "document.find_parts"
BY_AI = "identified_by_ai"  # in `quality`, until the officer saves the type or the pages


async def parts_of(session: AsyncSession, document: Document) -> list[Document]:
    query = (
        select(Document)
        .where(Document.part_of == document.id)
        .order_by(Document.page_from, Document.page_to, Document.id)
    )
    return list(await session.scalars(query))


def part_key(doc_type: str | None, page_from: int | None, page_to: int | None) -> tuple[Any, ...]:
    return (doc_type, page_from, page_to)


def new_part(parent: Document, doc_type: str, page_from: int, page_to: int) -> Document:
    pages = f"p {page_from}" if page_from == page_to else f"p {page_from}-{page_to}"
    stem = parent.original_filename.removesuffix(".pdf").removesuffix(".PDF")
    return Document(
        id=uuid.uuid4(),
        tender_id=parent.tender_id,
        bid_id=parent.bid_id,
        part_of=parent.id,
        page_from=page_from,
        page_to=page_to,
        doc_type=doc_type,
        original_filename=f"{stem} ({pages}).pdf",
        storage_key=parent.storage_key,
        content_type=parent.content_type,
        size_bytes=parent.size_bytes,
        sha256=parent.sha256,
        status=DocumentStatus.PROCESSED,
        quality={"readable": True, "pages": parent.quality.get("pages")},
    )


def seen_by_officer(document: Document) -> None:
    document.quality = {k: v for k, v in document.quality.items() if k != BY_AI}


def read_with_ai(session: AsyncSession, document: Document) -> Job:
    """The job that reads one file as the type the officer gave it."""
    document.quality = {**document.quality, "ai_status": "queued"}
    payload = {"document_id": str(document.id), "force_label": "yes"}
    return new_job(session, "document.extract", payload)
