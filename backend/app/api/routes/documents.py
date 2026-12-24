"""Single documents and background jobs.

GET /api/v1/documents/{id}            facts about a file (and what the worker found)
GET /api/v1/documents/{id}/download   the file itself; every download is audited
GET /api/v1/documents/{id}/pages/{n}  one page of it as a picture; audited too
GET /api/v1/documents/{id}/highlights where the words the AI read are on its pages
GET /api/v1/documents/{id}/find       where given words are on one of its pages
GET /api/v1/jobs/{id}                 progress of a background job
"""

import asyncio
import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from PIL.Image import DecompressionBombError
from pydantic import Field
from pypdfium2 import PdfiumError

from app.ai.pages import page_picture
from app.api.deps import require_roles
from app.core.db import SessionDep
from app.models import Document, Job, User, UserRole
from app.schemas.tender import DocumentRead, HighlightRead, JobRead
from app.services.access import get_document_for, get_tender_for
from app.services.audit import record_audit
from app.services.highlights import Box, Slow, Wanted
from app.services.page_words import places as find_places
from app.services.page_words import wanted_of
from app.services.storage import Storage, get_storage

router = APIRouter(tags=["documents"])

Staff = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER, UserRole.EVALUATOR))
]


@router.get("/documents/{document_id}", response_model=DocumentRead)
async def get_document(document_id: uuid.UUID, session: SessionDep, user: Staff) -> Document:
    return await get_document_for(session, user, document_id)


@router.get("/documents/{document_id}/download")
async def download_document(
    document_id: uuid.UUID,
    session: SessionDep,
    user: Staff,
    storage: Annotated[Storage, Depends(get_storage)],
    view: bool = False,
) -> StreamingResponse:
    document = await get_document_for(session, user, document_id)
    # Bidder documents are confidential: record who opened which file, and when.
    record_audit(
        session,
        action="document.downloaded",
        entity_type="document",
        entity_id=document.id,
        actor=user,
    )
    await session.commit()
    # Streamed through the API (not a direct storage link), so the login and department
    # checks above always apply. Starlette runs this blocking iterator in a thread.
    filename = quote(document.original_filename)  # safe for Marathi or other non-ASCII names
    inline = view and document.content_type in {"application/pdf", "image/png", "image/jpeg"}
    disposition = "inline" if inline else "attachment"
    return StreamingResponse(
        storage.iter_chunks(document.storage_key),
        media_type=document.content_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{filename}",
            "Content-Length": str(document.size_bytes),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/documents/{document_id}/pages/{number}")
async def view_page(
    document_id: uuid.UUID,
    number: int,
    session: SessionDep,
    user: Staff,
    storage: Annotated[Storage, Depends(get_storage)],
) -> Response:
    """Exactly one page, counted from 1 in the uploaded file."""
    document = await get_document_for(session, user, document_id)
    if document.content_type not in {"application/pdf", "image/png", "image/jpeg"}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This file has no pages to show")
    data = await asyncio.to_thread(storage.read, document.storage_key)
    try:
        picture = await asyncio.to_thread(page_picture, data, document.content_type, number)
    except (PdfiumError, OSError, DecompressionBombError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "This page can't be shown"
        ) from None
    if picture is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such page")
    record_audit(
        session,
        action="document.page_viewed",
        entity_type="document",
        entity_id=document.id,
        actor=user,
        after={"page": number},
    )
    await session.commit()
    return Response(
        picture,
        media_type="image/jpeg",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@router.get("/documents/{document_id}/highlights", response_model=list[HighlightRead])
async def highlights(
    document_id: uuid.UUID,
    session: SessionDep,
    user: Staff,
    storage: Annotated[Storage, Depends(get_storage)],
) -> list[HighlightRead]:
    """The document's own title and every value the AI read from it, each with its place. No AI
    call: the places are found by code (app/services/highlights.py)."""
    document = await get_document_for(session, user, document_id)
    if document.content_type not in {"application/pdf", "image/png", "image/jpeg"}:
        return []
    file = await session.get(Document, document.part_of) if document.part_of else document
    values, wanted = wanted_of(document, file)
    data = await asyncio.to_thread(storage.read, document.storage_key)
    try:
        places = await find_places(session, document, data, wanted)
    except (PdfiumError, OSError, DecompressionBombError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "This file can't be shown"
        ) from None
    await session.commit()  # the words of pages read now

    def boxes(name: str) -> list[Box]:
        """The value itself; if it is not there as such, the words it was read from."""
        exact = [box for key in wanted if key.startswith(f"{name}/") for box in places[key]]
        return exact or places[name]

    return [
        HighlightRead(name=name, value=value, page=wanted[name].page, boxes=boxes(name))
        for name, value in values.items()
    ]


Words = Annotated[str, Field(min_length=1, max_length=1000)]


@router.get("/documents/{document_id}/find", response_model=list[HighlightRead])
async def find(
    document_id: uuid.UUID,
    session: SessionDep,
    user: Staff,
    storage: Annotated[Storage, Depends(get_storage)],
    page: Annotated[int, Query(ge=1)],
    words: Annotated[list[Words] | None, Query(max_length=10)] = None,
    value: Annotated[list[Words] | None, Query(max_length=10)] = None,
) -> list[HighlightRead]:
    """Where these words are on one page: the sentence of the tender a requirement comes from,
    or the words that decided a bidder's result. `value` is the date, amount or name itself: it
    is looked for inside the words first, in every way it can be written. The names of the
    answers are "0", "1"… for the words and "value0", "value1"… for the values. Found by code,
    no AI call."""
    if not words and not value:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Give the words to look for")
    document = await get_document_for(session, user, document_id)
    if document.content_type not in {"application/pdf", "image/png", "image/jpeg"}:
        return []
    wanted = {str(n): Wanted(page, (text,)) for n, text in enumerate(words or [])}
    wanted |= {f"value{n}": Wanted(page, (text,), True) for n, text in enumerate(value or [])}
    data = await asyncio.to_thread(storage.read, document.storage_key)
    try:
        # Nobody waits for the slow reader only to see a sentence marked
        slow: Slow = "values" if value else "never"
        places = await find_places(session, document, data, wanted, slow)
    except (PdfiumError, OSError, DecompressionBombError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "This file can't be shown"
        ) from None
    await session.commit()  # the words of pages read now
    return [
        HighlightRead(name=name, value=item.texts[0], page=page, boxes=places[name])
        for name, item in wanted.items()
    ]


@router.get("/jobs/{job_id}", response_model=JobRead)
async def get_job(job_id: uuid.UUID, session: SessionDep, user: Staff) -> Job:
    job = await session.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    # A job is visible if the document or tender it works on is visible.
    if document_id := job.payload.get("document_id"):
        await get_document_for(session, user, uuid.UUID(document_id))
    elif tender_id := job.payload.get("tender_id"):
        await get_tender_for(session, user, uuid.UUID(tender_id))
    elif user.role is not UserRole.ADMIN:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return job
