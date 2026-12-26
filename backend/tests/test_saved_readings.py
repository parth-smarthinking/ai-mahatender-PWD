"""A deleted file that is uploaded again is not read again (app/modules/documents/reuse.py)."""

import uuid
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.ai.llm import FakeLLM
from app.infrastructure.storage.s3 import Storage
from app.models import Document, JobStatus, SavedReading
from app.modules.documents.reuse import KEY, REUSED, SAVED, extraction_key
from app.workers.runner import SessionFactory
from tests.conftest import AIBox, RecordingQueue
from tests.test_bid_check import reading
from tests.test_document_parts import identify, labels, upload
from tests.test_officer_flow import Flow, officer_flow

VALUES = {
    "FEE": {"required_amount": 0},
    "EMD": {"required_amount": 38100, "exemption_allowed": "no"},
}


async def test_a_deleted_file_uploaded_again_is_not_read_again(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    llm = labels("emd_receipt", "pan_details", "pan_details")
    first = await upload(flow, 3, llm)
    await identify(flow, db_session, first, llm)

    async def parts() -> list[Document]:
        query = select(Document).where(Document.part_of.is_not(None)).order_by(Document.page_from)
        return list(await db_session.scalars(query.execution_options(populate_existing=True)))

    receipt = (await parts())[0]
    fields = {"amount_inr": {"value": 38100, "page": 1, "confidence": 0.9}}
    receipt.extracted = {
        "doc_type": "emd_receipt", "fields": fields, KEY: extraction_key(receipt, True)
    }  # fmt: skip
    receipt.reviewed_facts = {"fields": {"amount_inr": 1}, "page": 1}
    await db_session.commit()
    assert (await flow.call("DELETE", first)).status_code == 204
    assert await parts() == []

    silent = FakeLLM(answers={})  # as if the AI could not be reached
    second = await upload(flow, 3, silent)
    assert await identify(flow, db_session, second, silent) == [("document.extract", "yes")] * 2
    assert silent.calls == []
    again = await parts()
    assert [(d.doc_type, d.page_from, d.page_to) for d in again] == [
        ("emd_receipt", 1, 1),
        ("pan_details", 2, 3),
    ]
    listed = await flow.ok("GET", f"{flow.tender}/documents")
    assert listed[0]["doc_type"] == "merged_file"
    assert listed[0]["quality"]["parts_status"] == "done"
    # An officer's answer is never kept
    assert again[0].reviewed_facts == {}
    saved = await db_session.get(SavedReading, extraction_key(again[0], True))
    assert saved is not None and saved.reading["fields"] == fields and REUSED not in saved.reading


async def _verified(
    flow: Flow, queue: RecordingQueue, llm: FakeLLM
) -> tuple[Any, JobStatus | None]:
    """Upload the file, start the verification and run the comparison."""
    document = await upload(flow, 1)
    await flow.ok("PUT", f"{document}/type", {"doc_type": "technical_other"})
    await flow.ok("POST", f"{flow.bid}/evaluation/run", {"documents_complete": True})
    status = await flow.run(str(queue.job_ids[-1]), llm)
    return document, status


async def test_the_same_comparison_is_not_made_again(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    ai: AIBox,
    queue: RecordingQueue,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    body = {"title": "Signed Integrity Pact", "code": "PACT"}
    await flow.ok("POST", f"{flow.tender}/criteria", body)
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    llm = FakeLLM()
    ai.client = llm
    blank = await upload(flow, 1)
    await flow.ok("PUT", f"{blank}/type", {"doc_type": "technical_other"})
    bid = await flow.ok("POST", f"{flow.bid}/evaluation/confirm", flow.items(draft, **VALUES))
    ids = [r["criterion_id"] for r in bid["results"]]
    pact = next(r["criterion_id"] for r in bid["results"] if r["code"] == "PACT")
    names = ["solvency", "epf", "esic", "labour_licence", "professional_tax", "machinery"]
    row = {"answer": "not_found", "reason": "Not there", "pages": [], "words": "", "company": ""}
    met = {
        "answer": "met",
        "reason": "Signed by Ram",
        "pages": ["F1-P1"],
        "words": "e-TENDER NOTICE No. PWDE/NSK/2026-27/001",
        "company": "",
    }
    information = [{"key": f"info:{name}", **row} for name in names]
    missing = [{"key": key, **row} for key in ids]
    found = [{"key": key, **(met if key == pact else row)} for key in ids]
    llm.answers["find_document_pages"] = reading("Integrity Pact signed by Ram")

    # The second look at what was not found gets no answer: no reason to stop, but not kept
    llm.answers["match_requirements"] = {"answers": missing + information}
    assert await flow.run(str(queue.job_ids[-1]), llm) is JobStatus.SUCCEEDED
    assert "match_again" in [call["schema_name"] for call in llm.calls]
    assert list(await db_session.scalars(select(SavedReading))) == []

    llm.answers["match_requirements"] = {"answers": found + information}
    assert (await flow.call("DELETE", blank)).status_code == 204
    document, status = await _verified(flow, queue, llm)
    assert status is JobStatus.SUCCEEDED

    async def result() -> dict[str, Any]:
        view = await flow.ok("GET", f"{flow.bid}/evaluation")
        assert view["ai_check"]["status"] == "done"
        return {r["code"]: r for r in view["results"]}["PACT"]

    before = await result()
    assert before["system_status"] == "MET"
    assert (await flow.call("DELETE", document)).status_code == 204

    silent = FakeLLM(answers={})
    again, status = await _verified(flow, queue, silent)
    assert status is JobStatus.SUCCEEDED and silent.calls == []
    after = await result()
    assert (after["system_status"], after["system_reason"]) == ("MET", before["system_reason"])
    assert after["evidence"][0]["document_id"] == again.rsplit("/", 1)[1]  # the new file

    # Another bidder with the same file is another question: the AI is asked
    await flow.add_bid("BID-2", "Quite Another Firm")
    _, status = await _verified(flow, queue, silent)
    assert status is JobStatus.FAILED and silent.calls


async def test_a_kept_reading_says_where_it_came_from(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    llm = labels("pan_details")
    first = await upload(flow, 1, llm)
    await identify(flow, db_session, first, llm)
    await flow.call("DELETE", first)
    second = await upload(flow, 1, llm)
    await identify(flow, db_session, second, FakeLLM(answers={}))
    document = await db_session.get(Document, uuid.UUID(second.rsplit("/", 1)[1]))
    assert document is not None
    await db_session.refresh(document, ["page_notes"])
    assert document.page_notes is not None and document.page_notes[REUSED] == SAVED
