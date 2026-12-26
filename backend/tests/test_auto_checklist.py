"""The system ticks the clear requirements; what is missing or not clear waits for the officer."""

import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.storage.s3 import Storage
from app.models import AuditLog, Criterion, Job, JobStatus
from app.modules.checklists.requirements import contested, is_unclear
from app.pipelines.pages import read_pages
from app.workers.runner import SessionFactory, run_job
from tests.conftest import AIBox, RecordingQueue
from tests.helpers import NIT_PDF
from tests.test_officer_flow import Flow, officer_flow
from tests.test_one_reading import CLASS, EMD, FEE, prepare, read_the_papers
from tests.test_tender_requirements import fake, item, upload_dtp

TWO_FEES = "Tender fee is Rs. 2500 on page 1, but the notice table shows Rs. 2,360."
WORDS = " ".join((read_pages(NIT_PDF.read_bytes(), "application/pdf", 1)[0].text or "").split()[:8])


def suggestion(kind: str, **params: Any) -> dict[str, Any]:
    return {"kind": kind, "params": params}


@pytest.mark.parametrize(
    ("text", "kinds"),
    [
        (TWO_FEES, {"tender_fee"}),
        ("Earnest money is Rs. 150000 on page 7, but Rs. 81600 on page 23.", {"earnest_money"}),
        ("The EMD is 1,50,000 or 81,600.", {"earnest_money"}),
        ("The amount is 2500 on page 1 and 2360 on page 4.", {"tender_fee"}),  # by its amount
        ("Earnest money must be paid online only (page 7), but page 27 allows a challan.", set()),
        ("The declaration form is at page 58 in the index but at page 61 in the list.", set()),
    ],
)
def test_two_amounts_make_a_payment_unclear(text: str, kinds: set[str]) -> None:
    found = [suggestion("tender_fee", required_amount=2500)]
    assert contested({"conflicts": [text], "suggestions": found}) == kinds


def test_a_value_the_officer_entered_is_not_replaced_silently() -> None:
    entered = Criterion(check="earnest_money", params={"required_amount": 25.0})
    entered.needs_verification = False
    asked = suggestion("earnest_money", required_amount=81600)
    assert is_unclear(asked, {}, [entered])
    assert not is_unclear(suggestion("earnest_money", required_amount=25), {}, [entered])
    entered.needs_verification = True  # only the department's standard value
    assert not is_unclear(asked, {}, [entered])


async def suggestions(flow: Flow) -> dict[str, dict[str, Any]]:
    page = await flow.ok("GET", f"{flow.tender}/requirements")
    return {s["title"]: s for s in page["suggestions"]}


async def test_opening_the_checklist_ticks_what_is_clear_once(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    paper = item("other", WORDS, 1, title="Affidavit", document_type="document_affidavit")
    some = item("other", WORDS[:40], 1, title="Partnership deed", conditional=True)
    await read_the_papers(flow, ai, queue, CLASS, FEE, EMD, paper, some)
    by_code, _ = await prepare(flow, ai)
    titles = [c["title"] for c in by_code.values()]
    assert titles.count("Affidavit") == 1  # though both tender files ask for it
    # A bidder it does not apply to must not fail it
    assert "Partnership deed (if applicable)" in titles
    assert all(s["added"] and not s["unclear"] for s in (await suggestions(flow)).values())
    logs = await db_session.scalars(select(AuditLog).where(AuditLog.action == "criterion.created"))
    assert {(log.after or {}).get("ticked_by") for log in logs} == {"system"}

    # Removed by the officer: it does not come back.
    gone = next(c for c in by_code.values() if c["title"] == "Affidavit")
    removed = await flow.call("DELETE", f"{flow.tender}/criteria/{gone['id']}")
    assert removed.is_success
    by_code, _ = await prepare(flow, ai)
    assert "Affidavit" not in {c["title"] for c in by_code.values()}


async def test_two_amounts_are_left_to_the_officer(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await read_the_papers(flow, ai, queue, CLASS, FEE, EMD)
    job = await db_session.scalar(select(Job).where(Job.kind == "tender.requirements"))
    assert job is not None
    job.result = {**(job.result or {}), "conflicts": [TWO_FEES]}
    await db_session.commit()

    by_code, _ = await prepare(flow, ai)
    assert by_code["FEE"]["params"]["required_amount"] is None  # empty: must be filled in
    assert by_code["REG"]["params"]["required_class"] == "A"
    fee = next(s for s in (await suggestions(flow)).values() if s["kind"] == "tender_fee")
    assert fee["unclear"] and not fee["added"]

    picked = {"job_id": str(job.id), "keys": [fee["key"]]}
    draft = await flow.ok("POST", f"{flow.tender}/requirements/add", picked)
    chosen = next(c for c in draft if c["code"] == "FEE")
    assert chosen["params"]["required_amount"] == 2500


async def test_what_the_officer_left_out_is_not_ticked_later(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await upload_dtp(flow)
    ai.client = fake(
        item("other", WORDS, 1, title="Wanted", document_type="document_affidavit"),
        item("other", WORDS[:40], 1, title="Not wanted", document_type="site_visit_report"),
        groups=[[0], [1]],
    )
    started = await flow.ok("POST", f"{flow.tender}/requirements/read")
    job = uuid.UUID(started["job_id"])
    assert (
        await run_job(job, session_factory, test_storage, queue, ai.client) is JobStatus.SUCCEEDED
    )
    page = await flow.ok("GET", f"{flow.tender}/requirements")
    assert not page["ticked"]  # no checklist yet
    keys = [s["key"] for s in page["suggestions"] if s["title"] == "Wanted"]
    picked = {"job_id": started["job_id"], "keys": keys}
    await flow.ok("POST", f"{flow.tender}/requirements/add", picked)
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    assert "Not wanted" not in {c["title"] for c in draft}


async def test_given_words_are_found_on_a_page(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    uploaded = await flow.upload("work_completion_certificate")
    path = f"/api/v1/documents/{uploaded['id']}/find"
    words = ["e-TENDER NOTICE No. PWDE/NSK/2026-27/001", "Zilla Parishad, Kolhapur"]
    query = str(httpx.QueryParams([("page", "1"), *(("words", w) for w in words)]))
    seen, missing = await flow.ok("GET", f"{path}?{query}")
    [box] = seen["boxes"]
    assert 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1
    assert missing["boxes"] == []  # not on this page, so not marked
    [value] = await flow.ok("GET", f"{path}?page=1&value=PWDE/NSK/2026-27/001")
    assert value["name"] == "value0" and len(value["boxes"]) == 1
    assert (await flow.call("GET", f"{path}?page=1")).status_code == 422
    assert (await api.get(f"{path}?{query}")).status_code == 401
