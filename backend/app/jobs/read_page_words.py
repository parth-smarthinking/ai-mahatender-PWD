"""Job "document.page_words": read a bidder's scanned pages ahead of time for the yellow marks.

Runs after the documents in a file are found, and after a document's details are read. It
looks for exactly what the viewer will look for, so everything the viewer needs is saved when
the officer opens a document (app/services/page_words.py). No AI call. The officer's steps
never wait for it, and if it fails the pages are read when they are opened.
"""

import asyncio
import fcntl
import time
import uuid
from collections.abc import AsyncGenerator, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from tempfile import gettempdir
from typing import Any

from sqlalchemy import or_, select

from app.jobs.context import JobContext
from app.jobs.find_signatures import find_signatures_after
from app.jobs.inspect_document import read_stored
from app.models import Document, Job, JobStatus
from app.services import page_reader
from app.services.highlights import OCR_AT_ONCE, PageKey, PageWords, Slow, locate, read_scans
from app.services.page_words import SHOWN, save_words, saved_words, wanted_of

KIND = "document.page_words"
WAIT_SECONDS = 600  # for details that the AI is still reading
LOOK_EVERY = 2.0


async def read_words_after(ctx: JobContext, document: Document) -> None:
    """Start reading this bidder's file for the marks, unless that is already going on."""
    file_id = document.part_of or document.id
    if document.bid_id is None or document.content_type not in SHOWN:
        return
    going_on = select(Job.id).where(
        Job.kind == KIND,
        Job.status.in_((JobStatus.QUEUED, JobStatus.RUNNING)),
        Job.payload["document_id"].astext == str(file_id),
    )
    if await ctx.session.scalar(going_on.limit(1)) is None:
        ctx.start_after(KIND, {"document_id": str(file_id)})


@asynccontextmanager
async def _slow_reader() -> AsyncGenerator[None]:
    """RapidOCR needs much memory and processor: one file at a time in all worker processes."""
    with (Path(gettempdir()) / "mahatender-rapidocr.lock").open("w") as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                await asyncio.sleep(LOOK_EVERY)
        try:
            yield
        finally:
            page_reader.forget_models()


class _Deleted(Exception):
    """The file was deleted while its pages were read."""


@dataclass
class _Reading:
    """The words of one file, saved bit by bit so that an opened document can use them."""

    ctx: JobContext
    file: Document
    data: bytes
    saved: PageWords
    kept: set[PageKey]

    async def documents(self) -> list[Document]:
        """The file and the documents in it, as they are now."""
        rows = await self.ctx.session.scalars(
            select(Document)
            .where(or_(Document.id == self.file.id, Document.part_of == self.file.id))
            .order_by(Document.page_from),
            execution_options={"populate_existing": True},
        )
        found = list(rows)
        await self.ctx.session.commit()  # no open transaction while pages are read
        if not found:
            raise _Deleted
        return found

    async def look(self, documents: Iterable[Document], slow: Slow) -> None:
        wanted = (wanted_of(document, self.file)[1] for document in documents)
        kind = self.file.content_type
        await asyncio.gather(
            *(locate(self.data, kind, items, self.saved, slow=slow) for items in wanted)
        )
        await self.save()

    async def save(self) -> None:
        new = {key: words for key, words in self.saved.items() if key not in self.kept}
        there = await save_words(self.ctx.session, self.file.id, new)
        await self.ctx.session.commit()
        if not there:
            raise _Deleted
        self.kept.update(new)


async def read_page_words(ctx: JobContext) -> dict[str, Any]:
    file = await ctx.session.get(Document, uuid.UUID(ctx.job.payload["document_id"]))
    if file is None or file.content_type not in SHOWN:
        return {"skipped": "no pages to read"}
    saved = await saved_words(ctx.session, file.sha256)
    reading = _Reading(ctx, file, await read_stored(ctx, file), saved, set(saved))
    try:
        result = await _read_all(reading)
    except _Deleted:
        return {"skipped": "the file was deleted"}
    await find_signatures_after(ctx, file)  # it needs the words
    return result


async def _read_all(reading: _Reading) -> dict[str, Any]:
    file, saved = reading.file, reading.saved
    # 1. Tesseract for what is marked in every document, as soon as its details are known.
    done: set[uuid.UUID] = set()
    until = time.monotonic() + WAIT_SECONDS
    while True:
        left = [d for d in await reading.documents() if d.id not in done]
        ready = [d for d in left if d.quality.get("ai_status") not in ("queued", "reading")]
        for some in batched(ready, OCR_AT_ONCE):
            await reading.look(some, slow="never")
        done |= {d.id for d in ready}
        if len(ready) == len(left) or time.monotonic() > until:
            break
        await asyncio.sleep(LOOK_EVERY)
    # 2. The other pages: a result may point to any page of the file.
    seen = {page for page, _ in saved}
    others = [n for n in range(1, int(file.quality.get("pages") or 1) + 1) if n not in seen]
    for few in batched(others, 2 * OCR_AT_ONCE):
        await read_scans(reading.data, file.content_type, few, "eng", saved)
        await reading.save()
    # 3. RapidOCR for what Tesseract did not find.
    async with _slow_reader():
        for document in await reading.documents():
            if document.id in done:
                await reading.look([document], slow="always")
    return {"documents": len(done), "pages": len({page for page, _ in saved})}
