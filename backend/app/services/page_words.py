"""The words of scanned pages, saved: a page is read once and then found in a moment.

Reading a scan takes 1 to 25 seconds. A background job (app/jobs/read_page_words.py) does it
after an upload; a page it has not reached yet is read when somebody opens it, and saved too.
The same file uploaded again uses the words saved for the first one.
"""

import uuid
from collections.abc import Collection
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.doc_types import load_document_types
from app.models import Document, PageWords
from app.services import highlights
from app.services.highlights import Box, Slow, Wanted, Word, parts_of, ways_to_say

SHOWN = frozenset({"application/pdf", "image/png", "image/jpeg"})  # files with pages to mark


async def saved_words(
    session: AsyncSession, sha256: str, pages: Collection[int] | None = None
) -> highlights.PageWords:
    """What was read before of this file (of these pages), whoever uploaded it."""
    query = (
        select(PageWords.page, PageWords.reader, PageWords.words)
        .join(Document, Document.id == PageWords.document_id)
        .where(Document.sha256 == sha256)
    )
    if pages is not None:
        query = query.where(PageWords.page.in_(pages))
    return {
        (page, reader): [Word(w[0], (w[1], w[2], w[3], w[4]), w[5]) for w in words]
        for page, reader, words in await session.execute(query)
    }


async def save_words(session: AsyncSession, file_id: uuid.UUID, new: highlights.PageWords) -> bool:
    """False if the file was deleted in the meantime. The caller commits."""
    if not new:
        return True
    rows = [
        {
            "document_id": file_id,
            "page": page,
            "reader": reader,
            "words": [
                [w.text.replace("\x00", ""), *(round(side, 5) for side in w.box), w.line]
                for w in words
            ],
        }
        for (page, reader), words in new.items()
    ]
    try:
        async with session.begin_nested():
            await session.execute(insert(PageWords).values(rows).on_conflict_do_nothing())
    except IntegrityError:
        return False
    return True


async def places(
    session: AsyncSession,
    document: Document,
    data: bytes,
    wanted: dict[str, Wanted],
    slow: Slow = "values",
) -> dict[str, list[Box]]:
    """locate() with the saved words; what had to be read now is saved. The caller commits."""
    saved = await saved_words(session, document.sha256, {item.page for item in wanted.values()})
    before = set(saved)
    found = await highlights.locate(data, document.content_type, wanted, saved, slow=slow)
    new = {key: words for key, words in saved.items() if key not in before}
    await save_words(session, document.part_of or document.id, new)
    return found


def wanted_of(
    document: Document, file: Document | None
) -> tuple[dict[str, Any], dict[str, Wanted]]:
    """What the viewer marks in a document: its title and every value the AI read. `file`: the
    upload it is in. The values by name, and what to look for: `name` is the sentence the
    value was read from, `name/0`, `name/1`... the value itself."""
    values: dict[str, Any] = {}
    wanted: dict[str, Wanted] = {}
    first = document.page_from or 1
    parts = (file.quality if file else {}).get("found_parts") or []
    title = next((p["title"] for p in parts if p["page_from"] == first), None)
    known = load_document_types().get(document.doc_type or "")
    if names := [name for name in (title, known.name if known else None) if name]:
        said = tuple(way for name in names for way in ways_to_say(name))
        values["title"] = names[0]
        # Without what is in brackets; a type's name from our own list is not a description
        wanted["title"] = Wanted(first, said, title=ways_to_say(names[0])[:2][-1])
    for name, fact in ((document.extracted or {}).get("fields") or {}).items():
        value, page = fact.get("value"), fact.get("page")
        if value in (None, "", [], {}) or not isinstance(page, int):
            continue
        values[name] = value
        wanted[name] = Wanted(page, (fact["quote"],) if fact.get("quote") else ())
        for n, part in enumerate(parts_of(value)):
            wanted[f"{name}/{n}"] = Wanted(page, (part,), is_value=True, near=name)
    return values, wanted
