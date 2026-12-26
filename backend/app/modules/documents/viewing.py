"""Opening one file: its bytes, one page as a picture, and where values are on its pages."""

import asyncio
import uuid

from PIL.Image import DecompressionBombError
from pypdfium2 import PdfiumError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import Invalid, NotFound
from app.infrastructure.storage.s3 import Storage
from app.models import Document, User
from app.modules.documents.highlights import Box, Slow, Wanted
from app.modules.documents.page_words import places as find_places
from app.modules.documents.page_words import wanted_of
from app.modules.documents.schemas import HighlightRead
from app.pipelines.pages import page_picture
from app.services.access import get_document_for
from app.services.audit import record_audit

WITH_PAGES = frozenset({"application/pdf", "image/png", "image/jpeg"})
_BROKEN = (PdfiumError, OSError, DecompressionBombError)


async def open_file(document_id: uuid.UUID, session: AsyncSession, user: User) -> Document:
    """The document, for its download. Bidder documents are confidential: who opened which
    file, and when, is recorded."""
    document = await get_document_for(session, user, document_id)
    record_audit(
        session,
        action="document.downloaded",
        entity_type="document",
        entity_id=document.id,
        actor=user,
    )
    await session.commit()
    return document


async def view_page(
    document_id: uuid.UUID, number: int, session: AsyncSession, user: User, storage: Storage
) -> bytes:
    """One page as a JPEG, counted from 1 in the uploaded file; recorded like a download."""
    document = await get_document_for(session, user, document_id)
    if document.content_type not in WITH_PAGES:
        raise NotFound("This file has no pages to show")
    data = await asyncio.to_thread(storage.read, document.storage_key)
    try:
        picture = await asyncio.to_thread(page_picture, data, document.content_type, number)
    except _BROKEN:
        raise Invalid("This page can't be shown") from None
    if picture is None:
        raise NotFound("There is no such page")
    record_audit(
        session,
        action="document.page_viewed",
        entity_type="document",
        entity_id=document.id,
        actor=user,
        after={"page": number},
    )
    await session.commit()
    return picture


async def _places(
    session: AsyncSession,
    storage: Storage,
    document: Document,
    wanted: dict[str, Wanted],
    slow: Slow | None = None,
) -> dict[str, list[Box]]:
    data = await asyncio.to_thread(storage.read, document.storage_key)
    try:
        if slow is None:
            found = await find_places(session, document, data, wanted)
        else:
            found = await find_places(session, document, data, wanted, slow)
    except _BROKEN:
        raise Invalid("This file can't be shown") from None
    await session.commit()  # the words of pages read now
    return found


async def highlights(
    document_id: uuid.UUID, session: AsyncSession, user: User, storage: Storage
) -> list[HighlightRead]:
    """The document's own title and every value the AI read from it, each with its place."""
    document = await get_document_for(session, user, document_id)
    if document.content_type not in WITH_PAGES:
        return []
    file = await session.get(Document, document.part_of) if document.part_of else document
    values, wanted = wanted_of(document, file)
    places = await _places(session, storage, document, wanted)

    def boxes(name: str) -> list[Box]:
        """The value itself; if it is not there as such, the words it was read from."""
        exact = [box for key in wanted if key.startswith(f"{name}/") for box in places[key]]
        return exact or places[name]

    return [
        HighlightRead(name=name, value=value, page=wanted[name].page, boxes=boxes(name))
        for name, value in values.items()
    ]


async def find(
    document_id: uuid.UUID,
    session: AsyncSession,
    user: User,
    storage: Storage,
    page: int,
    words: list[str] | None,
    value: list[str] | None,
) -> list[HighlightRead]:
    """Where these words, and these values, are on one page."""
    if not words and not value:
        raise Invalid("Give the words to look for")
    document = await get_document_for(session, user, document_id)
    if document.content_type not in WITH_PAGES:
        return []
    wanted = {str(n): Wanted(page, (text,)) for n, text in enumerate(words or [])}
    wanted |= {f"value{n}": Wanted(page, (text,), True) for n, text in enumerate(value or [])}
    # Nobody waits for the slow reader only to see a sentence marked
    places = await _places(session, storage, document, wanted, "values" if value else "never")
    return [
        HighlightRead(name=name, value=item.texts[0], page=page, boxes=places[name])
        for name, item in wanted.items()
    ]
