"""The full reading of the tender papers starts by itself, and the first checklist waits for it:
a bidder must not be checked against the five standard checks only."""

from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import FakeLLM
from app.ai.pages import read_pages
from app.jobs.runner import SessionFactory, run_job
from app.models import Document, DocumentStatus, Job, JobStatus
from app.services.storage import Storage
from tests.conftest import AIBox, RecordingQueue
from tests.helpers import NIT_PDF, TENDER_BODY
from tests.test_document_parts import upload
from tests.test_officer_flow import Flow, officer_flow
from tests.test_one_reading import CLASS, EMD, FEE, NOTICE_ANSWER, upload_nit
from tests.test_tender_requirements import fake, item, upload_second

WORDS = " ".join((read_pages(NIT_PDF.read_bytes(), "application/pdf", 1)[0].text or "").split()[:8])
AFFIDAVIT = item("other", WORDS, 1, title="Affidavit", document_type="document_affidavit")
VALUES = {
    "FEE": {"required_amount": 2500},
    "EMD": {"required_amount": 134600, "exemption_allowed": "no"},
}


def reader() -> FakeLLM:
    llm = fake(CLASS, FEE, EMD, AFFIDAVIT, groups=[[0], [1], [2], [3]])
    llm.answers["read_checklist_values"] = NOTICE_ANSWER
    return llm


async def readings(session: AsyncSession) -> list[Job]:
    query = select(Job).where(Job.kind == "tender.requirements").order_by(Job.created_at)
    return list(await session.scalars(query))


async def finish(flow: Flow, job: Job, queue: RecordingQueue, llm: FakeLLM) -> None:
    assert await run_job(job.id, flow.factory, flow.s3, queue, llm) is JobStatus.SUCCEEDED


async def bidder_with_file(flow: Flow, ai: AIBox) -> None:
    document = await upload(flow, 1)
    ai_client, ai.client = ai.client, None
    await flow.ok("PUT", f"{document}/type", {"doc_type": "technical_other"})
    ai.client = ai_client


async def confirm(flow: Flow, draft: list[dict[str, Any]]) -> httpx.Response:
    return await flow.call("POST", f"{flow.bid}/evaluation/confirm", flow.items(draft, **VALUES))


async def test_the_first_checklist_waits_for_the_full_reading(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await upload_nit(flow)
    ai.client = llm = reader()
    await bidder_with_file(flow, ai)
    [job] = await readings(db_session)  # started with the bidder's file, without a button
    assert queue.job_ids.count(job.id) == 1

    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    assert len(draft) == 5
    assert [j.id for j in await readings(db_session)] == [job.id]  # not read (and paid for) twice
    early = await confirm(flow, draft)
    assert early.status_code == 409 and "still reading" in early.json()["detail"]
    early = await flow.call("POST", f"{flow.tender}/criteria/confirm", {})
    assert early.status_code == 409 and "still reading" in early.json()["detail"]

    await finish(flow, job, queue, llm)
    draft = await flow.ok("GET", f"{flow.tender}/criteria")
    assert "Affidavit" in {c["title"] for c in draft}  # ticked by the system
    checked = (await confirm(flow, draft)).raise_for_status().json()
    assert len(checked["results"]) == len(draft) == 6

    # Confirmed: another bidder starts no new reading, and the same checklist is used at once.
    await flow.add_bid("BID-2", "Second Electricals")
    await bidder_with_file(flow, ai)
    assert len(await readings(db_session)) == 1
    draft = await flow.ok("GET", f"{flow.tender}/criteria")
    assert (await confirm(flow, draft)).is_success


async def test_changed_papers_are_read_again_before_confirming(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await upload_nit(flow)
    ai.client = llm = reader()
    await bidder_with_file(flow, ai)
    [first] = await readings(db_session)
    await finish(flow, first, queue, llm)
    first.created_at -= timedelta(minutes=5)  # a test is one transaction: all at the same time
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")

    await upload_second(flow)  # a corrigendum, still being checked
    assert (await confirm(flow, draft)).status_code == 409
    assert len(await readings(db_session)) == 1
    paper = await db_session.scalar(select(Document).where(Document.doc_type == "corrigendum"))
    assert paper is not None
    paper.status = DocumentStatus.PROCESSED
    await db_session.commit()

    refused = await confirm(flow, draft)
    assert refused.status_code == 409 and "reading them now" in refused.json()["detail"]
    _, second = await readings(db_session)
    assert queue.job_ids.count(second.id) == 1
    await finish(flow, second, queue, llm)
    draft = await flow.ok("GET", f"{flow.tender}/criteria")
    confirmed = await confirm(flow, draft)
    assert confirmed.is_success, confirmed.text


async def test_a_failed_reading_does_not_stop_the_officer(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await upload_nit(flow)
    ai.client = reader()
    await bidder_with_file(flow, ai)
    [job] = await readings(db_session)
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    job.status = JobStatus.FAILED  # e.g. the AI account's limit was reached
    await db_session.commit()
    assert (await confirm(flow, draft)).is_success


async def test_without_ai_nothing_waits(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await upload_nit(flow)
    await bidder_with_file(flow, ai)
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    assert await readings(db_session) == []
    assert (await confirm(flow, draft)).is_success


async def test_the_order_of_opening_and_reading_does_not_matter(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    seen = []
    for opened_first in (True, False):
        if not opened_first:
            body = {**TENDER_BODY, "reference_no": "SECOND/2026"}
            second = await flow.ok("POST", "/api/v1/tenders", body)
            flow.tender = f"/api/v1/tenders/{second['id']}"
            await flow.add_bid("BID-1", "Demo Electricals")
        await upload_nit(flow)
        ai.client = llm = reader()
        await bidder_with_file(flow, ai)
        jobs = await readings(db_session)
        [job] = [j for j in jobs if flow.tender.endswith(j.payload["tender_id"])]
        if opened_first:
            await flow.ok("POST", f"{flow.tender}/criteria/prepare")
        await finish(flow, job, queue, llm)
        if not opened_first:
            await flow.ok("POST", f"{flow.tender}/criteria/prepare")
        draft = await flow.ok("GET", f"{flow.tender}/criteria")
        seen.append([(c["code"], c["title"], c["params"]) for c in draft])
    assert seen[0] == seen[1]
