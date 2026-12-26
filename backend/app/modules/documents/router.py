"""Document details, downloads, previews, and evidence.

GET /api/v1/documents/{id}            facts about a file (and what the worker found)
GET /api/v1/documents/{id}/download   the file itself; every download is audited
GET /api/v1/documents/{id}/pages/{n}  one page of it as a picture; audited too
GET /api/v1/documents/{id}/highlights where the words the AI read are on its pages
GET /api/v1/documents/{id}/find       where given words are on one of its pages
"""

import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import StreamingResponse
from pydantic import Field

from app.core.db import SessionDep
from app.infrastructure.storage.s3 import Storage, get_storage
from app.models import Document
from app.modules.documents import viewing
from app.modules.documents.schemas import DocumentRead, HighlightRead
from app.modules.identity.dependencies import Staff
from app.services.access import get_document_for

router = APIRouter(tags=["documents"])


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
    document = await viewing.open_file(document_id, session, user)
    # Streamed through the API (not a direct storage link), so the login and department
    # checks above always apply. Starlette runs this blocking iterator in a thread.
    filename = quote(document.original_filename)  # safe for Marathi or other non-ASCII names
    inline = view and document.content_type in viewing.WITH_PAGES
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
    picture = await viewing.view_page(document_id, number, session, user, storage)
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
    call: the places are found by code (app/modules/documents/highlights.py)."""
    return await viewing.highlights(document_id, session, user, storage)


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
    return await viewing.find(document_id, session, user, storage, page, words, value)
