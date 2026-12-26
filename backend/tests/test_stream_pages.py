"""Labelling starts with the first pages while the rest are still being drawn (speed plan, step 4).

The pages and the questions are the same as before; only the waiting is gone."""

import asyncio
import io
from collections.abc import AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass, field
from typing import Any

import pytest
from pypdf import PdfReader, PdfWriter

from app.core.pdfium import PDFIUM_LOCK
from app.infrastructure.ai.llm import Content, LLMResult
from app.pipelines.find_parts import PAGES_PER_CALL, find_parts
from app.pipelines.pages import Page, read_pages, stream_pages
from tests.helpers import NIT_PDF, SCANNED_LICENCE
from tests.test_batch_boundary import EDGE, PAN_ONE, TYPES, Script, pages, spans

PDF = "application/pdf"


def typed_and_scanned() -> bytes:
    """The typed tender notice, then a scan: both kinds of page in one file."""
    writer = PdfWriter()
    for page in PdfReader(NIT_PDF).pages:
        writer.add_page(page)
    writer.append(PdfReader(SCANNED_LICENCE))
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


async def every(stream: AsyncIterator[Page]) -> list[Page]:
    return [page async for page in stream]


async def test_streamed_pages_are_the_pages_read() -> None:
    data = typed_and_scanned()
    streamed = await every(stream_pages(data, PDF, 200, show_garbled=True))
    assert streamed == read_pages(data, PDF, 200, show_garbled=True)
    assert streamed[0].png is None and streamed[-1].png is not None  # typed ... scanned
    assert await every(stream_pages(data, PDF, 2)) == read_pages(data, PDF, 2)


async def test_stopping_early_stops_the_drawing_and_frees_pdfium() -> None:
    async with aclosing(stream_pages(typed_and_scanned(), PDF, 200)) as stream:
        async for _page in stream:
            break
    assert PDFIUM_LOCK.acquire(blocking=False)  # the drawing thread let go of pdfium
    PDFIUM_LOCK.release()


async def test_a_broken_file_raises_where_the_pages_are_read() -> None:
    with pytest.raises(Exception):  # noqa: B017 (pdfium's own error type)
        await every(stream_pages(b"%PDF-1.4 not really a pdf", PDF, 200))


@dataclass
class FirstCallSeen(Script):
    """Script that notes when the first labelling question arrives."""

    asked: asyncio.Event = field(default_factory=asyncio.Event)

    async def complete_json(self, **kwargs: Any) -> LLMResult:
        if kwargs["schema_name"] == "find_document_pages":
            self.asked.set()
        return await super().complete_json(**kwargs)


async def test_the_first_pages_are_labelled_before_the_last_are_drawn() -> None:
    llm = FirstCallSeen(EDGE, follows=PAN_ONE | {10})
    drawn = pages()

    async def slow_file() -> AsyncIterator[Page]:
        for page in drawn:
            if page.number == PAGES_PER_CALL + 1:
                await llm.asked.wait()  # page 9 is drawn only once page 1-8 were asked about
            yield page

    found = await asyncio.wait_for(find_parts(llm, slow_file(), TYPES), timeout=5)
    listed = await find_parts(Script(EDGE, follows=PAN_ONE | {10}), drawn, TYPES)
    assert (
        spans(found)
        == spans(listed)
        == [("pan_details", 1, 7), ("work_completion_certificate", 8, 10)]
    )
    assert found.notes == listed.notes and found.read == listed.read == 10


@dataclass
class Slow(Script):
    started: asyncio.Event = field(default_factory=asyncio.Event)
    cancelled: list[bool] = field(default_factory=list)

    async def complete_json(self, **kwargs: Any) -> LLMResult:
        self.started.set()
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            self.cancelled.append(True)
            raise
        return await super().complete_json(**kwargs)


async def test_a_file_that_breaks_half_way_fails_and_stops_the_questions() -> None:
    llm = Slow(EDGE)

    async def breaks() -> AsyncIterator[Page]:
        for page in pages()[:PAGES_PER_CALL]:
            yield page
        await llm.started.wait()  # the question about pages 1-8 is being answered
        raise ValueError("page 9 is damaged")

    with pytest.raises(ValueError, match="damaged"):
        await asyncio.wait_for(find_parts(llm, breaks(), TYPES), timeout=5)
    assert llm.cancelled == [True]


async def test_content_is_unchanged_by_streaming() -> None:
    """The same batches of pages as the list version: the AI gets the same questions."""
    sent: list[list[str]] = []

    @dataclass
    class Recording(Script):
        async def complete_json(self, **kwargs: Any) -> LLMResult:
            content: list[Content] = kwargs["content"]
            if kwargs["schema_name"] == "find_document_pages":
                sent.append([repr(item)[:80] for item in content])
            return await super().complete_json(**kwargs)

    async def one_by_one() -> AsyncIterator[Page]:
        for page in pages(20):
            yield page

    types = {n: "pan_details" for n in range(1, 21)}
    await find_parts(Recording(types), pages(20), TYPES)
    listed = sorted(sent)
    sent.clear()
    await find_parts(Recording(types), one_by_one(), TYPES)
    assert sorted(sent) == listed and len(listed) == 3  # 8 + 8 + 4 pages
