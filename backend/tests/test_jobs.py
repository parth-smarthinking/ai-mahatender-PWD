"""The background job runner and the document inspection job (no Celery needed)."""

import hashlib
import io
import uuid
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path

import pytest
from botocore.exceptions import EndpointConnectionError
from PIL import Image
from pypdf import PdfWriter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.infrastructure.ai.llm import FakeLLM
from app.infrastructure.storage.s3 import Storage
from app.models import Document, DocumentStatus, Job, JobStatus, Tender
from app.modules.documents.jobs.inspect_document import inspect_bytes
from app.modules.jobs.locks import lock_key
from app.modules.jobs.service import new_job, unfinished_jobs
from app.workers.runner import CUT_OFF, MAX_RESTARTS, RESTARTS, run_job
from tests.conftest import RecordingQueue
from tests.helpers import NIT_PDF, SCANNED_LICENCE, make_department

Factory = Callable[[], AbstractAsyncContextManager[AsyncSession]]


async def stored_document(
    session: AsyncSession, storage: Storage, data: bytes
) -> tuple[Document, Job]:
    """Puts bytes in the test bucket and creates the rows an upload would create."""
    department = await make_department(session, f"D{uuid.uuid4().hex[:6]}")
    tender = Tender(
        department_id=department.id,
        reference_no=f"T-{uuid.uuid4().hex[:8]}",
        title="Test tender",
        work_category="pwd_electrical",
        estimated_cost=1,
    )
    session.add(tender)
    await session.flush()
    key = f"tests/{uuid.uuid4()}.pdf"
    storage.put(key, io.BytesIO(data), "application/pdf")
    document = Document(
        tender_id=tender.id,
        original_filename="file.pdf",
        storage_key=key,
        content_type="application/pdf",
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )
    session.add(document)
    await session.flush()
    job = new_job(session, "document.inspect", {"document_id": str(document.id)})
    await session.flush()
    return document, job


async def test_typed_pdf_is_inspected(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    document, job = await stored_document(db_session, test_storage, NIT_PDF.read_bytes())

    queue = RecordingQueue()
    assert await run_job(job.id, session_factory, test_storage, queue) is JobStatus.SUCCEEDED
    assert job.progress == 100 and job.started_at and job.finished_at
    assert document.status is DocumentStatus.PROCESSED
    assert document.quality["readable"] is True
    assert document.quality["pages"] >= 1
    assert document.quality["needs_ocr"] is False  # it has real text
    assert "ai_status" not in document.quality
    assert not queue.job_ids


async def test_scanned_pdf_is_flagged_for_ocr(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    document, job = await stored_document(db_session, test_storage, SCANNED_LICENCE.read_bytes())
    await run_job(job.id, session_factory, test_storage, RecordingQueue())
    assert document.quality["needs_ocr"] is True  # only an image: step 5 must OCR it


async def test_changed_file_fails_the_job(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    document, job = await stored_document(db_session, test_storage, NIT_PDF.read_bytes())
    document.sha256 = "0" * 64  # as if someone swapped the file in storage
    await db_session.flush()

    assert (
        await run_job(job.id, session_factory, test_storage, RecordingQueue()) is JobStatus.FAILED
    )
    failed = await db_session.get(Job, job.id)
    assert failed is not None and failed.error and "fingerprint" in failed.error
    refreshed = await db_session.get(Document, document.id)
    assert refreshed is not None and refreshed.status is DocumentStatus.FAILED


async def test_a_job_runs_only_once(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    _, job = await stored_document(db_session, test_storage, NIT_PDF.read_bytes())
    await run_job(job.id, session_factory, test_storage, RecordingQueue())
    finished_at = job.finished_at
    # the queue delivers the same message again: nothing happens
    assert (
        await run_job(job.id, session_factory, test_storage, RecordingQueue())
        is JobStatus.SUCCEEDED
    )
    assert job.finished_at == finished_at


async def test_a_job_that_was_cut_off_is_started_again(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    _, job = await stored_document(db_session, test_storage, NIT_PDF.read_bytes())
    job.status = JobStatus.RUNNING  # its process was killed: nobody holds its lock
    await db_session.commit()
    assert job.id in await unfinished_jobs(db_session)
    assert (
        await run_job(job.id, session_factory, test_storage, RecordingQueue())
        is JobStatus.SUCCEEDED
    )
    assert job.payload[RESTARTS] == 1
    assert job.id not in await unfinished_jobs(db_session)


async def test_a_job_that_stops_the_worker_every_time_is_given_up(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    document, job = await stored_document(db_session, test_storage, NIT_PDF.read_bytes())
    job.status = JobStatus.RUNNING
    job.payload = {**job.payload, RESTARTS: MAX_RESTARTS}
    await db_session.commit()
    assert (
        await run_job(job.id, session_factory, test_storage, RecordingQueue()) is JobStatus.FAILED
    )
    assert job.error == CUT_OFF and document.status is DocumentStatus.FAILED


async def test_an_email_that_was_cut_off_is_not_sent_again(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    job = new_job(db_session, "shortfall.email", {"shortfall_id": str(uuid.uuid4())})
    job.status = JobStatus.RUNNING
    await db_session.commit()
    assert (
        await run_job(job.id, session_factory, test_storage, RecordingQueue()) is JobStatus.FAILED
    )


async def test_a_job_that_another_process_does_is_left_alone(
    db_session: AsyncSession,
    session_factory: Factory,
    test_storage: Storage,
    test_database_url: str,
) -> None:
    _, job = await stored_document(db_session, test_storage, NIT_PDF.read_bytes())
    job.status = JobStatus.RUNNING
    await db_session.commit()
    engine = create_async_engine(test_database_url, poolclass=NullPool)
    async with engine.connect() as other:
        await other.execute(select(func.pg_advisory_xact_lock(lock_key(job.id))))
        assert (
            await run_job(job.id, session_factory, test_storage, RecordingQueue())
            is JobStatus.RUNNING
        )
    await engine.dispose()
    assert job.status is JobStatus.RUNNING and RESTARTS not in job.payload


def test_a_short_storage_outage_does_not_fail_a_job(monkeypatch: pytest.MonkeyPatch) -> None:
    storage = Storage(bucket="b", waits=(0.0, 0.0))
    tries = 0

    def read(key: str) -> bytes:
        nonlocal tries
        tries += 1
        if tries < 3:
            raise EndpointConnectionError(endpoint_url="http://storage")
        return b"file"

    monkeypatch.setattr(storage, "_read", read)
    assert storage.read("key") == b"file" and tries == 3
    monkeypatch.setattr(storage, "_waits", ())  # a person's request says so at once
    tries = 0
    with pytest.raises(EndpointConnectionError):
        storage.read("key")
    assert tries == 1


def test_corrupt_pdf_is_reported_not_crashed() -> None:
    result = inspect_bytes(b"%PDF-1.7\nthis is not really a pdf", "application/pdf")
    assert result["readable"] is False
    assert result["problem"] == "corrupt"


def test_password_protected_pdf_is_reported(tmp_path: Path) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt(user_password="secret", owner_password="secret")
    buffer = io.BytesIO()
    writer.write(buffer)
    assert inspect_bytes(buffer.getvalue(), "application/pdf") == {
        "readable": False,
        "problem": "password_protected",
    }


@pytest.mark.parametrize(
    ("content_type", "needs_ocr"),
    [
        ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", False),
    ],
)
def test_non_pdf_files(content_type: str, needs_ocr: bool) -> None:
    assert inspect_bytes(b"...", content_type) == {"readable": True, "needs_ocr": needs_ocr}


def test_a_picture_must_open() -> None:
    whole = io.BytesIO()
    Image.new("RGB", (400, 400), "red").save(whole, "PNG")
    data = whole.getvalue()
    assert inspect_bytes(data, "image/png") == {"readable": True, "needs_ocr": True}
    assert inspect_bytes(data[: len(data) // 2], "image/png")["problem"] == "corrupt"
    assert inspect_bytes(b"...", "image/jpeg")["readable"] is False


async def test_inspect_starts_extraction_after_it_succeeds(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    document, job = await stored_document(db_session, test_storage, NIT_PDF.read_bytes())
    queue = RecordingQueue()
    await run_job(job.id, session_factory, test_storage, queue, FakeLLM(answers={}))

    assert len(queue.job_ids) == 1  # enqueued only after inspect's result was saved
    assert document.quality["ai_status"] == "queued"
    follow_up = await db_session.get(Job, queue.job_ids[0])
    assert follow_up is not None and follow_up.kind == "document.extract"
