"""One uploaded PDF with many documents in it."""

import io
import uuid
from typing import Any

import httpx
import pytest
from botocore.exceptions import ClientError
from pypdf import PdfReader, PdfWriter
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.criteria.doc_types import load_document_types
from app.infrastructure.ai.llm import FakeLLM
from app.infrastructure.storage.s3 import Storage
from app.models import Document, Job, JobStatus
from app.pipelines.find_parts import ranges
from app.pipelines.pages import read_pages
from app.workers.runner import SessionFactory, run_job
from tests.conftest import AIBox, RecordingQueue
from tests.helpers import NIT_PDF, SAMPLE_TENDER
from tests.test_officer_flow import Flow, officer_flow


def _typed_pages() -> list[Any]:
    """Distinct typed pages: the NIT's, then the synthetic bidders' typed papers. No page
    twice: an exact copy of a page is not sent to the AI (app/pipelines/pages.py set_aside), so a
    repeated page would take its original's label instead of the one a test scripts."""
    pages = list(PdfReader(io.BytesIO(NIT_PDF.read_bytes())).pages)
    for path in sorted((SAMPLE_TENDER / "bidders").glob("*/*.pdf")):
        pages += [p for p in PdfReader(path).pages if len((p.extract_text() or "").strip()) >= 50]
    return pages


TYPED_PAGES = _typed_pages()


def merged_pdf(pages: int, variant: int = 0) -> bytes:
    """`variant` makes another file with the same pages: the same bytes would reuse the
    first file's AI reading (app/modules/documents/reuse.py)."""
    assert pages <= len(TYPED_PAGES)
    writer = PdfWriter()
    for page in TYPED_PAGES[:pages]:
        writer.add_page(page)
    if variant:
        writer.add_metadata({"/Subject": f"variant {variant}"})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


async def upload(flow: Flow, pages: int, llm: FakeLLM | None = None, variant: int = 0) -> str:
    response = await flow.api.post(
        f"{flow.bid}/documents",
        headers=flow.headers,
        files={"file": ("all.pdf", merged_pdf(pages, variant), "application/pdf")},
    )
    body = response.raise_for_status().json()
    assert await flow.run(body["job_id"], llm) is JobStatus.SUCCEEDED
    return f"{flow.bid}/documents/{body['document']['id']}"


def part(doc_type: str, first: int, last: int) -> dict[str, Any]:
    return {"doc_type": doc_type, "page_from": first, "page_to": last}


LICENCE = part("electrical_contractor_licence", 1, 2)
EMD = part("emd_receipt", 3, 3)


async def test_a_merged_file_is_verified_like_separate_files(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, evaluator = await officer_flow(api, db_session, session_factory, test_storage)
    document = await upload(flow, 6)
    parts = f"{document}/parts"

    async def put(*rows: dict[str, Any], headers: Any = None) -> httpx.Response:
        return await flow.call("PUT", parts, {"parts": list(rows)}, headers)

    assert (await put(LICENCE, headers=evaluator)).status_code == 403
    assert (await put(part("emd_receipt", 5, 7))).status_code == 422  # only 6 pages
    assert (await put(part("emd_receipt", 4, 3))).status_code == 422
    assert (await put(part("no_such_type", 1, 1))).status_code == 422
    assert (await put(part("merged_file", 1, 1))).status_code == 422
    assert (await put(EMD, EMD)).status_code == 422

    saved = (await put(LICENCE, EMD, part("tender_fee_receipt", 3, 4))).json()
    assert [(d["doc_type"], d["page_from"], d["page_to"]) for d in saved] == [
        ("electrical_contractor_licence", 1, 2),
        ("emd_receipt", 3, 3),  # one page may be in two documents
        ("tender_fee_receipt", 3, 4),
    ]
    assert saved[1]["original_filename"] == "all (p 3).pdf"
    listed = await flow.ok("GET", flow.tender + "/documents")
    assert next(d for d in listed if d["part_of"] is None)["doc_type"] == "merged_file"
    changed = await flow.call("PUT", f"{document}/type", {"doc_type": "emd_receipt"})
    assert changed.status_code == 409
    inner = await flow.call("PUT", f"{flow.bid}/documents/{saved[0]['id']}/parts", {"parts": []})
    assert inner.status_code == 409

    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    values = {
        "FEE": {"required_amount": 0},
        "EMD": {"required_amount": 38100, "exemption_allowed": "no"},
    }
    body = flow.items(draft, **values)
    results = {
        r["code"]: r
        for r in (await flow.ok("POST", f"{flow.bid}/evaluation/confirm", body))["results"]
    }
    assert results["LICENCE"]["system_status"] == "UNCLEAR"
    assert results["REG"]["system_status"] == "NOT_MET"  # it is not among the documents
    asked = {q["document_id"] for q in results["EMD"]["details"]["questions"]}
    assert asked == {saved[1]["id"]}

    # An answer about one document stays when another one is corrected.
    facts = f"{flow.bid}/documents/{saved[0]['id']}/facts"
    await flow.ok("PUT", facts, {"valid_upto": "2028-03-31"})
    run, again = f"{flow.bid}/evaluation/run", {"documents_complete": True}
    await flow.ok("POST", run, again)
    moved = (await put(LICENCE, part("emd_receipt", 4, 4))).json()
    assert moved[0]["id"] == saved[0]["id"] and moved[1]["id"] != saved[1]["id"]
    assert moved[0]["reviewed_facts"]["fields"] == {"valid_upto": "2028-03-31"}
    assert (await flow.ok("GET", f"{flow.bid}/evaluation"))["verification_dirty"] is True
    results = {r["code"]: r for r in (await flow.ok("POST", run, again))["results"]}
    assert results["LICENCE"]["system_status"] == "MET"

    # Saving the same ranges changes nothing; no ranges makes it one file again.
    await put(LICENCE, part("emd_receipt", 4, 4))
    assert (await flow.ok("GET", f"{flow.bid}/evaluation"))["verification_dirty"] is False
    assert (await put()).json() == []
    assert (await flow.call("POST", run, again)).status_code == 409  # choose its type


async def test_the_ai_reads_only_the_pages_of_the_document(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    ai.client = llm = FakeLLM()
    document = await upload(flow, 12, llm)  # no type: first, what is in it?
    assert llm.calls == []
    kind = load_document_types()["emd_receipt"]
    nothing = {"value": None, "page": 2, "quote": None, "confidence": 0}
    fields = {f.name: dict(nothing) for f in kind.fields}
    fields["paid_at"]["page"] = 9  # no such page
    llm.answers = {
        "classify_document": {"doc_type": "emd_receipt", "confidence": 1, "reason": ""},
        "extract_emd_receipt": {"fields": fields, "issues": []},
    }
    rows = [part("emd_receipt", 5, 6), part("site_visit_report", 7, 12)]
    saved = await flow.ok("PUT", f"{document}/parts", {"parts": rows})
    assert [d["quality"].get("ai_status") for d in saved] == ["queued", None]
    assert await flow.run(str(queue.job_ids[-1]), llm) is JobStatus.SUCCEEDED
    row = await db_session.get(Document, uuid.UUID(saved[0]["id"]))
    assert row is not None
    await db_session.refresh(row)
    assert [p["number"] for p in row.extracted["pages"]] == [5, 6]
    # "page 2" of the document is page 6 of the file, where the proof link must open
    assert row.extracted["fields"]["payer_name"]["page"] == 6
    assert row.extracted["fields"]["paid_at"]["page"] is None
    sent = str(llm.calls[0]["content"])
    assert "Page 1 (" in sent and "Page 5 (" not in sent


async def test_the_ai_suggests_the_documents(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    document = await upload(flow, 4)
    find = f"{document}/parts/find"
    assert (await flow.call("POST", find)).status_code == 409  # AI off
    assert (await flow.ok("GET", f"{flow.bid}/evaluation"))["bidder_ai"] is False

    def label(page: int, doc_type: str, first: bool) -> dict[str, Any]:
        return {"page": page, "doc_type": doc_type, "first_page": first, "title": f"Paper {page}"}

    pages = [
        label(1, "emd_receipt", True),
        label(2, "pan_details", True),
        label(3, "pan_details", False),
        label(99, "pan_details", True),
    ]
    ai.client = llm = FakeLLM(answers={"find_document_pages": {"pages": pages}})
    assert (await flow.ok("GET", f"{flow.bid}/evaluation"))["bidder_ai"] is True
    await flow.ok("POST", find)
    await flow.ok("POST", find)  # a second click starts nothing new
    assert len(queue.job_ids) == 2
    job = str(queue.job_ids[-1])

    monkeypatch.setattr(get_settings(), "ai_bidder_documents", False)
    assert await flow.run(job, llm) is JobStatus.SUCCEEDED
    assert llm.calls == []  # switched off in between: nothing is sent
    monkeypatch.setattr(get_settings(), "ai_bidder_documents", True)

    await flow.ok("POST", find)
    assert await flow.run(str(queue.job_ids[-1]), llm) is JobStatus.SUCCEEDED
    listed = (await flow.ok("GET", f"{flow.tender}/documents"))[0]
    assert listed["quality"]["parts_status"] == "done"
    assert listed["quality"]["found_parts"] == [
        {**part("emd_receipt", 1, 1), "title": "Paper 1"},
        {**part("pan_details", 2, 3), "title": "Paper 2"},
    ]
    assert listed["quality"]["unread_pages"] == [4]
    assert listed["doc_type"] == "merged_file"

    ai.client = FakeLLM()
    await flow.ok("POST", find)
    assert await flow.run(str(queue.job_ids[-1]), ai.client) is JobStatus.FAILED
    listed = (await flow.ok("GET", f"{flow.tender}/documents"))[0]
    assert listed["status"] == "processed" and listed["quality"]["parts_status"] == "failed"


async def test_a_file_uploaded_by_mistake_can_be_deleted(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, evaluator = await officer_flow(api, db_session, session_factory, test_storage)
    document = await upload(flow, 3)
    keep = await upload(flow, 2)
    (inner, _) = await flow.ok("PUT", f"{document}/parts", {"parts": [LICENCE, EMD]})
    row = await db_session.get(Document, uuid.UUID(document.rsplit("/", 1)[1]))
    assert row is not None
    key = row.storage_key
    assert (await flow.call("DELETE", document, headers=evaluator)).status_code == 403
    part_path = f"{flow.bid}/documents/{inner['id']}"
    assert (await flow.call("DELETE", part_path)).status_code == 409

    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    values = {
        "FEE": {"required_amount": 0},
        "EMD": {"required_amount": 38100, "exemption_allowed": "no"},
    }
    await flow.ok("PUT", f"{keep}/type", {"doc_type": "technical_other"})
    confirm = f"{flow.bid}/evaluation/confirm"
    await flow.ok("POST", confirm, flow.items(draft, **values))

    assert (await flow.call("DELETE", document)).status_code == 204
    assert (await flow.call("DELETE", document)).status_code == 404
    left = await flow.ok("GET", f"{flow.tender}/documents")
    assert [d["id"] for d in left] == [keep.rsplit("/", 1)[1]]  # the parts went with it
    with pytest.raises(ClientError):
        test_storage.read(key)
    assert (await flow.ok("GET", f"{flow.bid}/evaluation"))["verification_dirty"] is True
    results = await flow.ok("POST", f"{flow.bid}/evaluation/run", {"documents_complete": True})
    assert {r["code"]: r["system_status"] for r in results["results"]}["LICENCE"] == "NOT_MET"

    await flow.ok("POST", f"{flow.bid}/evaluation/accept-all", {})
    for failing in (r for r in results["results"] if r["system_status"] == "NOT_MET"):
        path = f"{flow.bid}/evaluation/{failing['criterion_id']}"
        await flow.ok("PUT", path, {"status": "NOT_MET"})
    await flow.ok("POST", f"{flow.bid}/evaluation/finalize")
    assert (await flow.call("DELETE", keep)).status_code == 409  # the result is final


def labels(*types: str) -> FakeLLM:
    rows = [
        {"page": n, "doc_type": kind, "first_page": kind not in types[: n - 1], "title": kind}
        for n, kind in enumerate(types, 1)
    ]
    return FakeLLM(answers={"find_document_pages": {"pages": rows}})


async def identify(flow: Flow, session: AsyncSession, document: str, llm: FakeLLM) -> list[Any]:
    """Run the job the inspection started; returns the readings by the AI that follow. The
    pages are read for the yellow marks after them."""
    row = await session.get(Document, uuid.UUID(document.rsplit("/", 1)[1]))
    assert row is not None
    await session.refresh(row)
    assert row.quality["parts_status"] == "queued"
    queue = RecordingQueue()
    job = uuid.UUID(row.quality["parts_job"])
    done = await run_job(job, flow.factory, flow.s3, queue, llm)
    assert done is JobStatus.SUCCEEDED
    jobs = [await session.get(Job, job_id) for job_id in queue.job_ids]
    kinds = [job.kind for job in jobs if job]
    assert "document.page_words" not in kinds[:-1]
    return [
        (job.kind, job.payload["force_label"])
        for job in jobs
        if job and job.kind != "document.page_words"
    ]


async def test_a_merged_file_identifies_itself(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    llm = labels("emd_receipt", "pan_details", "pan_details", "site_visit_report")
    document = await upload(flow, 4, llm)
    follow_ups = await identify(flow, db_session, document, llm)
    assert follow_ups == [("document.extract", "yes")] * 2  # the AI doesn't read site reports
    listed = await flow.ok("GET", f"{flow.tender}/documents")
    assert [(d["doc_type"], d["page_from"], d["page_to"]) for d in listed[1:]] == [
        ("emd_receipt", 1, 1),
        ("pan_details", 2, 3),
        ("site_visit_report", 4, 4),
    ]
    assert listed[0]["doc_type"] == "merged_file"
    assert listed[0]["quality"]["identified_by_ai"] is True
    # The officer agrees (saving the same pages keeps the documents), and the mark goes.
    for d in listed[1:]:
        row = await db_session.get(Document, uuid.UUID(d["id"]))
        assert row is not None
        row.quality = {**row.quality, "ai_status": "done"}
    rows = [part(d["doc_type"], d["page_from"], d["page_to"]) for d in listed[1:]]
    saved = await flow.ok("PUT", f"{document}/parts", {"parts": rows})
    assert [d["id"] for d in saved] == [d["id"] for d in listed[1:]]
    listed = await flow.ok("GET", f"{flow.tender}/documents")
    assert "identified_by_ai" not in listed[0]["quality"]


async def test_one_document_gets_its_type(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    llm = labels("emd_receipt", "emd_receipt")
    document = await upload(flow, 2, llm)
    assert await identify(flow, db_session, document, llm) == [("document.extract", "yes")]
    (listed,) = await flow.ok("GET", f"{flow.tender}/documents")
    assert listed["doc_type"] == "emd_receipt" and listed["part_of"] is None
    assert listed["quality"]["identified_by_ai"] is True

    # Nothing recognised: the officer chooses, as before. (Another file: the same one would
    # reuse the reading above.)
    llm = labels("blank_or_separator", "blank_or_separator")
    document = await upload(flow, 2, llm, variant=1)
    assert await identify(flow, db_session, document, llm) == []
    files = await flow.ok("GET", f"{flow.tender}/documents")
    listed = next(d for d in files if document.endswith(d["id"]))
    assert listed["doc_type"] is None and listed["quality"]["parts_status"] == "done"


async def test_the_officers_choice_is_never_replaced(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    llm = labels("emd_receipt", "pan_details")
    document = await upload(flow, 2, llm)
    await flow.ok("PUT", f"{document}/type", {"doc_type": "site_visit_report"})
    assert await identify(flow, db_session, document, llm) == []
    (listed,) = await flow.ok("GET", f"{flow.tender}/documents")
    assert listed["doc_type"] == "site_visit_report"
    assert len(listed["quality"]["found_parts"]) == 2


def test_page_labels_become_ranges() -> None:
    def label(doc_type: str, first: bool = False) -> dict[str, Any]:
        return {"doc_type": doc_type, "first_page": first, "title": " A  b "}

    labels = {
        1: label("blank_or_separator", True),
        2: label("pan_details"),  # first seen: a document starts even if the AI says otherwise
        3: label("pan_details"),
        4: label("pan_details", True),
        # 5 is missing: never bridged
        6: label("pan_details"),
        7: label("technical_other"),
    }
    found = [(p["doc_type"], p["page_from"], p["page_to"]) for p in ranges(labels, 7)]
    assert found == [
        ("pan_details", 2, 3),
        ("pan_details", 4, 4),
        ("pan_details", 6, 6),
        ("technical_other", 7, 7),
    ]


def test_pages_keep_their_own_numbers() -> None:
    data = merged_pdf(6)
    read = read_pages(data, "application/pdf", 8, first=3, last=5)
    assert [p.number for p in read] == [3, 4, 5]
    assert [p.number for p in read_pages(data, "application/pdf", 2, first=3)] == [3, 4]
    assert Settings.model_fields["max_bidder_upload_mb"].default == 100
