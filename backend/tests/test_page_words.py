"""The words of scanned pages are read ahead of time and saved; progress is counted in pages."""

import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.storage.s3 import Storage
from app.models import Document, DocumentStatus, Job, JobStatus, PageWords
from app.modules.documents import highlights
from app.modules.documents.highlights import Word
from app.modules.documents.page_words import save_words, saved_words
from app.modules.evaluation.progress import percent_done
from app.modules.evaluation.progress_schemas import DocumentProgress, StepState
from app.modules.jobs.service import new_job
from app.workers.runner import SessionFactory
from tests.test_document_parts import upload
from tests.test_officer_flow import Flow, officer_flow

LINE = [Word("INTEGRITY", (0.1, 0.1, 0.2, 0.12), 0), Word("PACT", (0.21, 0.1, 0.3, 0.12), 0)]


class Readers:
    """Both text readers, counted: Tesseract reads LINE, RapidOCR nothing."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.quick = self.slow = 0
        monkeypatch.setattr(highlights, "text_words", lambda *_: [])  # every page is a scan
        monkeypatch.setattr(highlights, "ocr_words", self.ocr_words)
        monkeypatch.setattr(highlights, "read_lines", self.read_lines)

    def ocr_words(self, *_: Any) -> list[Word]:
        self.quick += 1
        return LINE

    def read_lines(self, *_: Any) -> list[Any]:
        self.slow += 1
        return []


async def _bidders_file(
    flow: Flow, session: AsyncSession, pages: int, title: str
) -> tuple[Document, str]:
    path = await upload(flow, pages)
    document = await session.get(Document, uuid.UUID(path.rsplit("/", 1)[-1]))
    assert document is not None
    found = [{"doc_type": "technical_other", "page_from": 1, "page_to": 1, "title": title}]
    document.quality = {**document.quality, "found_parts": found, "ai_status": "done"}
    await session.commit()
    return document, f"/api/v1/documents/{document.id}/highlights"


async def _read_ahead(flow: Flow, session: AsyncSession, document: Document) -> Job:
    job = new_job(session, "document.page_words", {"document_id": str(document.id)})
    await session.commit()
    await flow.run(str(job.id))
    await session.refresh(job)
    return job


async def test_pages_are_read_before_anybody_opens_them(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    document, path = await _bidders_file(flow, db_session, 3, "Integrity Pact with the owner")
    readers = Readers(monkeypatch)
    job = await _read_ahead(flow, db_session, document)
    assert job.status is JobStatus.SUCCEEDED, job.error
    assert readers.quick == 3  # every page, once
    rows = await db_session.scalar(select(func.count()).select_from(PageWords))
    assert rows is not None and rows >= 3

    before = (readers.quick, readers.slow)
    [title] = [h for h in await flow.ok("GET", path) if h["name"] == "title"]
    assert title["boxes"] == [[0.1, 0.1, 0.3, 0.12]]
    assert (readers.quick, readers.slow) == before  # nothing had to be read now
    # A result of the check may point to any page
    [seen] = await flow.ok("GET", path.replace("highlights", "find?page=3&words=Integrity%20pact"))
    assert seen["boxes"] and (readers.quick, readers.slow) == before


async def test_a_page_opened_early_is_read_once_and_saved(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    document, path = await _bidders_file(flow, db_session, 1, "Integrity Pact")
    readers = Readers(monkeypatch)
    for _ in range(2):
        assert (await flow.ok("GET", path))[0]["boxes"]
    assert (readers.quick, readers.slow) == (1, 0)
    # The words go with the file, and a reading that comes too late is no error
    await db_session.execute(delete(Document).where(Document.id == document.id))
    await db_session.commit()
    assert await saved_words(db_session, document.sha256) == {}
    assert await save_words(db_session, document.id, {(1, "tesseract:eng"): LINE}) is False


async def test_a_file_stays_usable_when_reading_ahead_fails(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    document, _ = await _bidders_file(flow, db_session, 1, "Integrity Pact")

    def broken(*_: Any) -> list[Word]:
        raise OSError("broken page")

    monkeypatch.setattr(highlights, "text_words", broken)
    job = await _read_ahead(flow, db_session, document)
    assert job.status is JobStatus.FAILED
    await db_session.refresh(document)
    assert document.status is DocumentStatus.PROCESSED
    assert document.quality["ai_status"] == "done"
    progress = await flow.ok("GET", f"{flow.bid}/progress")
    assert progress["running"] is False


def _documents(*states: StepState) -> list[DocumentProgress]:
    return [DocumentProgress(id=uuid.uuid4(), doc_type=None, page=1, state=s) for s in states]


@pytest.mark.parametrize(
    ("opened", "finding", "read", "states", "percent"),
    [
        ("running", None, 0, (), 0),
        ("done", "waiting", 0, (), 0),
        ("done", "running", 0, (), 0),  # was half way, though no page was read
        ("done", "running", 48, (), 44),
        ("done", "running", 97, (), 90),
        ("done", "done", 97, ("done", "running", "waiting", "failed"), 95),
        ("done", "done", 97, ("done", "failed"), 100),
        ("done", "done", 97, (), 100),
        ("done", None, 0, ("running",), 0),  # the officer gave the type
        ("done", None, 0, ("done",), 100),
        ("done", None, 0, (), 100),  # the AI is off
        ("failed", None, 0, (), 100),
    ],
)
def test_the_bar_follows_the_pages(
    opened: StepState,
    finding: StepState | None,
    read: int,
    states: tuple[StepState, ...],
    percent: int,
) -> None:
    assert percent_done(opened, finding, 97, read, _documents(*states)) == percent
