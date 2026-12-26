"""The same file is read by the AI once (app/modules/documents/reuse.py, plan step 1.2)."""

from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.infrastructure.ai.llm import FakeLLM
from app.infrastructure.storage.s3 import Storage
from app.models import Document, JobStatus
from app.modules.documents.reuse import KEY, REUSED, extraction_key, notes_key, reading_key
from app.modules.evaluation.jobs.check_bid import _notes
from app.modules.jobs.context import JobContext
from app.pipelines.find_parts import Found, found_again, page_notes
from app.workers.runner import run_job
from tests.conftest import RecordingQueue
from tests.test_ai import B2_TURNOVER, Factory, stored, turnover_answers

TYPES = {"pan_details": "PAN card"}


async def read(
    session: AsyncSession, factory: Factory, storage: Storage, llm: FakeLLM, data: bytes
) -> Document:
    document, job = await stored(session, storage, data)
    assert await run_job(job.id, factory, storage, RecordingQueue(), llm) is JobStatus.SUCCEEDED
    await session.refresh(document)
    return document


async def test_the_same_file_is_read_once(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    data = B2_TURNOVER.read_bytes()
    first_llm = FakeLLM(answers=turnover_answers())
    first = await read(db_session, session_factory, test_storage, first_llm, data)
    assert first_llm.calls and first.extracted[KEY]

    again = FakeLLM(answers={})  # would fail if it were asked anything
    second = await read(db_session, session_factory, test_storage, again, data)
    assert again.calls == []
    assert second.extracted[REUSED] == str(first.id)
    assert {k: v for k, v in second.extracted.items() if k != REUSED} == first.extracted
    assert second.doc_type == "turnover_ca_certificate"
    assert second.quality["ai_status"] == "done"


async def test_what_an_officer_reviewed_is_never_copied(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    data = B2_TURNOVER.read_bytes()
    first = await read(db_session, session_factory, test_storage, FakeLLM(turnover_answers()), data)
    first.reviewed_facts = {"turnover_by_fy": {"value": "changed by the officer"}}
    await db_session.commit()
    second = await read(db_session, session_factory, test_storage, FakeLLM({}), data)
    assert second.reviewed_facts == {}


async def test_a_different_label_is_read_again(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    data = B2_TURNOVER.read_bytes()
    await read(db_session, session_factory, test_storage, FakeLLM(turnover_answers()), data)
    document, job = await stored(db_session, test_storage, data)
    document.doc_type = "turnover_ca_certificate"  # labelled: another reading key
    await db_session.commit()
    llm = FakeLLM(answers=turnover_answers())
    await run_job(job.id, session_factory, test_storage, RecordingQueue(), llm)
    assert llm.calls
    assert REUSED not in document.extracted


def test_the_key_follows_everything_the_reading_depends_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = Document(sha256="a" * 64, page_from=None, page_to=None, doc_type=None)
    base = extraction_key(document, False)
    assert extraction_key(document, False) == base  # stable
    assert extraction_key(document, True) != base
    assert extraction_key(Document(sha256="b" * 64), False) != base
    for change in ({"page_from": 2}, {"doc_type": "pan_details"}):
        other = Document(sha256="a" * 64, page_from=None, page_to=None, doc_type=None)
        for name, value in change.items():
            setattr(other, name, value)
        assert extraction_key(other, False) != base
    assert notes_key(document, TYPES) != notes_key(document, {**TYPES, "x": "y"})
    assert reading_key("extract", "a") != reading_key("notes", "a")

    monkeypatch.setattr(get_settings(), "ai_model", "another-model")
    assert extraction_key(document, False) != base


async def test_page_notes_of_the_same_file_are_reused(
    db_session: AsyncSession, test_storage: Storage, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = B2_TURNOVER.read_bytes()
    first, job = await stored(db_session, test_storage, data)
    second, _ = await stored(db_session, test_storage, data)
    found = Found(
        parts=[{"doc_type": "turnover_ca_certificate", "page_from": 1, "page_to": 1}],
        notes=[{"page": 1, "notes": "Turnover certificate", "readable": True}],
    )
    first.page_notes = {**page_notes(found, first.sha256, 1, read=1), KEY: notes_key(first, TYPES)}
    await db_session.commit()

    llm = FakeLLM(answers={})
    ctx = JobContext(session=db_session, storage=test_storage, job=job, llm=llm)
    monkeypatch.setattr(
        "app.modules.evaluation.jobs.check_bid.type_list", lambda names, technical: TYPES
    )
    notes: dict[str, Any] = await _notes(ctx, second)
    assert llm.calls == []
    assert notes[REUSED] == str(first.id)
    assert found_again(notes).parts == found.parts
    assert second.page_notes == notes
