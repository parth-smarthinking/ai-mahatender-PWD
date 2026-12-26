"""Plan step 1.5: the tender papers are read once. A finished reading of all the papers
(Requirements) also fills the checklist's values, so the notice is not read again."""

import uuid
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.ai.llm import FakeLLM
from app.infrastructure.storage.s3 import Storage
from app.models import JobStatus
from app.modules.checklists.starter import combined, is_complete, notice_from_reading
from app.workers.runner import SessionFactory, run_job
from tests.conftest import AIBox, RecordingQueue
from tests.helpers import NIT_PDF
from tests.test_officer_flow import Flow, officer_flow
from tests.test_tender_requirements import fake, item, upload_dtp, upload_second

CLASS = item("pwd_registration", "PWD registration certificate (Electrical, Class A)", 2,
             required_class="A")  # fmt: skip
FEE = item("tender_fee", "Tender fee Rs. 2,500 (non-refundable)", 1, required_amount=2500)
EMD = item("earnest_money", "Earnest Money Deposit (EMD) Rs. 1,34,600", 1, required_amount=134600)
NOTICE_ANSWER = {
    "tender_fee__required_amount": {"value": 2500, "page": 1, "quote": "fee", "confidence": 0.9}
}


def suggestion(kind: str, checked: bool = True, **params: Any) -> dict[str, Any]:
    return {"kind": kind, "params": params, "page": 3, "quote": "q", "quote_checked": checked,
            "document_id": "dtp"}  # fmt: skip


def test_values_are_taken_from_a_reading() -> None:
    reading = {
        "suggestions": [
            suggestion("pwd_registration", required_class="A"),
            suggestion("earnest_money", False, required_amount=134600, exemption_allowed=None),
            suggestion("average_turnover", percent_of_estimated_cost=50),  # not a checklist value
        ]
    }
    notice = notice_from_reading(reading)
    assert notice is not None and notice.document_id == "dtp"
    assert set(notice.answers) == {
        "pwd_registration__required_class",
        "earnest_money__required_amount",
    }
    assert notice.answers["pwd_registration__required_class"]["confidence"] == 0.95
    assert notice.answers["earnest_money__required_amount"]["confidence"] == 0.7  # from a picture
    assert notice_from_reading({"suggestions": []}) is None
    assert not is_complete(notice)  # no tender fee

    more = {
        "suggestions": [
            suggestion("tender_fee", required_amount=2500),
            suggestion("pwd_registration", required_class="B"),
        ]
    }
    filled = combined(notice, notice_from_reading(more))
    assert filled is not None and is_complete(filled)
    assert filled.answers["pwd_registration__required_class"]["value"] == "A"  # first one kept


async def upload_nit(flow: Flow) -> None:
    uploaded = await flow.api.post(
        f"{flow.tender}/documents",
        headers=flow.headers,
        data={"doc_type": "nit"},
        files={"file": ("nit.pdf", NIT_PDF.read_bytes() + b"\n%nit\n", "application/pdf")},
    )
    assert await flow.run(uploaded.raise_for_status().json()["job_id"]) is JobStatus.SUCCEEDED


async def read_the_papers(flow: Flow, ai: AIBox, queue: RecordingQueue, *items: Any) -> None:
    await upload_nit(flow)
    await upload_dtp(flow)
    ai.client = fake(*items, groups=[[n] for n in range(len(items))])
    started = await flow.ok("POST", f"{flow.tender}/requirements/read")
    job = uuid.UUID(started["job_id"])
    assert await run_job(job, flow.factory, flow.s3, queue, ai.client) is JobStatus.SUCCEEDED


async def prepare(flow: Flow, ai: AIBox) -> tuple[dict[str, Any], FakeLLM]:
    ai.client = llm = FakeLLM(answers={"read_checklist_values": NOTICE_ANSWER})
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    return {c["code"]: c for c in draft}, llm


async def test_the_checklist_uses_the_reading_without_asking_the_ai_again(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await read_the_papers(flow, ai, queue, CLASS, FEE, EMD)
    by_code, llm = await prepare(flow, ai)
    assert llm.calls == []  # no second reading
    assert by_code["REG"]["params"]["required_class"] == "A"
    assert by_code["REG"]["source"] == "nit_ai"
    assert by_code["FEE"]["params"]["required_amount"] == 2500
    assert by_code["FEE"]["nit_evidence"]["page"] == 1
    assert by_code["FEE"]["nit_evidence"]["quote"] == FEE["quote"]


async def test_a_gap_in_the_reading_is_filled_from_the_notice(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await read_the_papers(flow, ai, queue, CLASS, EMD)  # the fee was missed
    by_code, llm = await prepare(flow, ai)
    assert [c["schema_name"] for c in llm.calls] == ["read_checklist_values"]
    assert by_code["REG"]["params"]["required_class"] == "A"  # from the reading
    assert by_code["FEE"]["params"]["required_amount"] == 2500  # from the notice


async def test_an_out_of_date_reading_is_not_used(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await read_the_papers(flow, ai, queue, CLASS, FEE, EMD)
    await upload_second(flow)  # a corrigendum came after the reading
    by_code, llm = await prepare(flow, ai)
    assert [c["schema_name"] for c in llm.calls] == ["read_checklist_values"]
    assert by_code["REG"]["params"]["required_class"] == "A"  # template value, not the reading
    assert by_code["REG"]["source"] != "nit_ai"
