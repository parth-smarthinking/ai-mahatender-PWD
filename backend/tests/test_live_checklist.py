"""What the officer sees while a bidder's files are processed: the live checklist, the checklist
values read ahead of time, a bidder without a Bid ID, and the places of the words the AI read."""

import uuid
from dataclasses import dataclass, field
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import FakeLLM, LLMResult
from app.jobs.runner import SessionFactory
from app.models import Document, Job, JobStatus
from app.services.storage import Storage
from tests.conftest import AIBox, RecordingQueue
from tests.test_document_parts import upload
from tests.test_officer_flow import Flow, officer_flow
from tests.test_one_reading import NOTICE_ANSWER, prepare, upload_nit
from tests.test_tender_requirements import upload_second

VALUES = {
    "FEE": {"required_amount": 0},
    "EMD": {"required_amount": 38100, "exemption_allowed": "no"},
}


@dataclass
class Watching(FakeLLM):
    """Looks at the officer's screen each time the AI is asked something."""

    flow: Flow | None = None
    seen: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    async def complete_json(self, **call: Any) -> LLMResult:
        assert self.flow is not None
        self.seen.append((call["schema_name"], await screen(self.flow)))
        return await super().complete_json(**call)


async def screen(flow: Flow) -> dict[str, Any]:
    return dict(await flow.ok("GET", f"{flow.bid}/progress"))


def label(page: int, doc_type: str) -> dict[str, Any]:
    return {"page": page, "doc_type": doc_type, "first_page": True, "title": f"Paper {page}"}


async def test_a_files_steps_are_ticked_while_it_is_read(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    ai: AIBox,
    queue: RecordingQueue,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    document = await upload(flow, 2)
    quiet = await screen(flow)
    assert quiet["running"] is False and quiet["requirements"] == []
    assert quiet["files"][0]["opened"] == "done" and quiet["files"][0]["finding"] is None

    pages = [label(1, "work_completion_certificate"), label(2, "technical_other")]
    ai.client = llm = Watching(
        answers={
            "find_document_pages": {"pages": pages},
            "check_document_boundary": {"continues": False},
        },
        flow=flow,
    )
    await flow.ok("POST", f"{document}/parts/find")
    assert (await screen(flow))["files"][0]["finding"] == "waiting"
    assert await flow.run(str(queue.job_ids[-1]), llm) is JobStatus.SUCCEEDED

    (first, before), (second, after) = llm.seen
    assert (first, second) == ("find_document_pages", "check_document_boundary")
    assert before["running"] is True
    file = before["files"][0]
    assert (file["finding"], file["pages_read"], file["found"]) == ("running", 0, [])
    assert file["percent"] == 0  # no page is read yet: the bar has not moved
    file = after["files"][0]
    assert file["pages_read"] == 2 and file["percent"] == 90
    assert file["found"] == [{"doc_type": "work_completion_certificate", "page": 1}]

    done = (await screen(flow))["files"][0]  # found; its certificate is now waiting to be read
    assert done["finding"] == "done" and done["pages_read"] == 2 and done["found"] == []
    [certificate] = done["documents"]
    assert certificate["doc_type"] == "work_completion_certificate"
    assert (certificate["page"], certificate["state"]) == (1, "waiting")


async def test_the_checklist_is_ticked_while_it_is_compared(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    ai: AIBox,
    queue: RecordingQueue,
) -> None:
    flow, evaluator = await officer_flow(api, db_session, session_factory, test_storage)
    document = await upload(flow, 1)
    await flow.ok("PUT", f"{document}/type", {"doc_type": "technical_other"})
    await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    await flow.ok("POST", f"{flow.tender}/criteria", {"title": "Signed Pact", "code": "PACT"})
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    page = {**label(1, "technical_other"), "notes": "a pact", "readable": True}
    ai.client = llm = Watching(
        answers={"find_document_pages": {"pages": [page]}, "match_requirements": {"answers": []}},
        flow=flow,
    )
    await flow.ok("POST", f"{flow.bid}/evaluation/confirm", flow.items(draft, **VALUES))
    waiting = await screen(flow)
    assert waiting["running"] is True
    assert len(waiting["requirements"]) == 6
    assert {r["state"] for r in waiting["requirements"]} == {"waiting"}
    assert "Signed Pact" in {r["title"] for r in waiting["requirements"]}

    job_id = str(queue.job_ids[-1])
    assert await flow.run(job_id, llm) is JobStatus.SUCCEEDED
    first, second = [view for name, view in llm.seen if name == "match_requirements"]
    assert {r["state"] for r in first["requirements"]} == {"running"}  # the first six
    assert {r["state"] for r in second["requirements"]} == {"done"}  # now the information list
    after = await screen(flow)
    assert after["running"] is False and after["requirements"] == []
    job = await db_session.get(Job, uuid.UUID(job_id))
    assert job is not None and "requirements" in (job.result or {})
    assert isinstance((job.result or {})["requirements"], int)  # its own result, not the ticks
    assert (await flow.call("GET", f"{flow.bid}/progress", headers=evaluator)).status_code == 200
    assert (await api.get(f"{flow.bid}/progress")).status_code == 401


async def test_the_notice_is_read_while_the_bidders_files_are_processed(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    ai: AIBox,
    queue: RecordingQueue,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await upload_nit(flow)
    llm = FakeLLM(answers={"read_checklist_values": NOTICE_ANSWER})
    ai.client = llm
    await upload(flow, 1)
    job = await db_session.get(Job, queue.job_ids[-2])
    assert job is not None and job.kind == "tender.checklist_values"
    full = await db_session.get(Job, queue.job_ids[-1])  # everything else the papers ask for
    assert full is not None and full.kind == "tender.requirements"
    started = len(queue.job_ids)
    await upload(flow, 2)
    assert (
        len(queue.job_ids) == started + 1
    )  # the second file's own job: the notice is not read twice

    assert await flow.run(str(job.id), llm) is JobStatus.SUCCEEDED
    assert await flow.ok("GET", f"{flow.tender}/criteria") == []  # no checklist made by itself
    by_code, asked = await prepare(flow, ai)
    assert asked.calls == []  # nothing left to wait for
    assert by_code["FEE"]["params"]["required_amount"] == 2500


async def test_values_read_from_older_papers_are_not_used(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    ai: AIBox,
    queue: RecordingQueue,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await upload_nit(flow)
    ai.client = llm = FakeLLM(answers={"read_checklist_values": NOTICE_ANSWER})
    await upload(flow, 1)
    assert await flow.run(str(queue.job_ids[-2]), llm) is JobStatus.SUCCEEDED
    await upload_second(flow)  # a corrigendum came after that
    _, asked = await prepare(flow, ai)
    assert [c["schema_name"] for c in asked.calls] == ["read_checklist_values"]


async def test_a_bidder_needs_a_name_but_no_bid_id(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    bids = f"{flow.tender}/bids"
    bid = await flow.ok("POST", bids, {"company": {"name": "Sai Electricals"}})
    assert bid["official_bid_id"] is None
    assert (await flow.call("POST", bids, {"official_bid_id": "BID-9"})).status_code == 422
    # Without a Bid ID or PAN the same name twice is a slip of the hand
    twice = {"company": {"name": "sai electricals"}}
    assert (await flow.call("POST", bids, twice)).status_code == 409
    await flow.ok("POST", bids, {**twice, "official_bid_id": "BID-10"})

    flow.bid = f"{bids}/{bid['id']}"
    document = await upload(flow, 1)
    await flow.ok("PUT", f"{document}/type", {"doc_type": "technical_other"})
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    checked = await flow.ok("POST", f"{flow.bid}/evaluation/confirm", flow.items(draft, **VALUES))
    assert len(checked["results"]) == 5
    await flow.ok("PUT", f"{flow.bid}/official-id", {"official_bid_id": "BID-11"})  # added later


async def test_the_words_the_ai_read_have_a_place_on_the_page(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    uploaded = await flow.upload("work_completion_certificate")
    document = await db_session.get(Document, uuid.UUID(uploaded["id"]))
    assert document is not None

    def fact(value: Any, quote: str | None) -> dict[str, Any]:
        return {"value": value, "page": 1, "quote": quote, "confidence": 0.9}

    document.extracted = {
        "fields": {
            "name_of_work": fact("Notice", "e-TENDER NOTICE No. PWDE/NSK/2026-27/001"),
            "client": fact("Zilla Parishad Kolhapur", "Zilla Parishad, Kolhapur"),
            "completion_date": fact(None, None),
            "turnover_by_fy": fact({"2025-26": "PWDE/NSK/2026-27/001"}, "words not on the page"),
        }
    }
    await db_session.commit()
    path = f"/api/v1/documents/{uploaded['id']}/highlights"
    found = {h["name"]: h for h in await flow.ok("GET", path)}
    assert set(found) == {
        "title",
        "name_of_work",
        "client",
        "turnover_by_fy",
    }  # nothing read: nothing to mark
    [box] = found["name_of_work"]["boxes"]
    assert 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1
    assert len(found["turnover_by_fy"]["boxes"]) == 1  # the value itself, without its sentence
    assert found["client"]["boxes"] == []  # not on this page, so not marked
    assert (await api.get(path)).status_code == 401
