"""The officer's three steps for one bidder: upload, confirm the checklist, see the results."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.ai.llm import FakeLLM
from app.infrastructure.storage.s3 import Storage
from app.models import AuditLog, Document, DocumentStatus, JobStatus, Tender, UserRole
from app.workers.runner import SessionFactory, run_job
from tests.conftest import AIBox, RecordingQueue
from tests.helpers import NIT_PDF, SAMPLE_TENDER, TENDER_BODY, auth, make_department, make_user

CLOSING = "2026-11-27T15:00:00+05:30"


class Flow:
    """One tender and one bidder, with short names for the calls the screens make."""

    def __init__(
        self, api: httpx.AsyncClient, headers: dict[str, str], factory: SessionFactory, s3: Storage
    ) -> None:
        self.api, self.headers, self.factory, self.s3 = api, headers, factory, s3
        self.tender = self.bid = ""

    async def call(
        self, method: str, path: str, json: Any = None, headers: dict[str, str] | None = None
    ) -> httpx.Response:
        return await self.api.request(method, path, json=json, headers=headers or self.headers)

    async def ok(self, method: str, path: str, json: Any = None) -> Any:
        return (await self.call(method, path, json)).raise_for_status().json()

    async def start(self) -> None:
        tender = await self.ok("POST", "/api/v1/tenders", TENDER_BODY)
        self.tender = f"/api/v1/tenders/{tender['id']}"
        await self.add_bid("BID-1", "Demo Electricals")

    async def add_bid(self, bid_id: str, company: str) -> None:
        bid = await self.ok(
            "POST",
            f"{self.tender}/bids",
            {"official_bid_id": bid_id, "company": {"name": company}},
        )
        self.bid = f"{self.tender}/bids/{bid['id']}"

    async def upload(self, kind: str | None, *, inspect: bool = True) -> dict[str, Any]:
        response = await self.api.post(
            f"{self.bid}/documents",
            headers=self.headers,
            data={"doc_type": kind} if kind else {},
            files={"file": ("file.pdf", NIT_PDF.read_bytes(), "application/pdf")},
        )
        body = response.raise_for_status().json()
        if inspect:
            await self.run(body["job_id"])
        return dict(body["document"])

    async def run(self, job_id: str, llm: FakeLLM | None = None) -> JobStatus | None:
        return await run_job(uuid.UUID(job_id), self.factory, self.s3, RecordingQueue(), llm)

    def items(self, draft: list[dict[str, Any]], **values: dict[str, Any]) -> dict[str, Any]:
        return {
            "bid_submission_end": CLOSING,
            "items": [{"id": c["id"], "params": values.get(c["code"], {})} for c in draft],
        }


async def officer_flow(
    api: httpx.AsyncClient, session: AsyncSession, factory: SessionFactory, s3: Storage
) -> tuple[Flow, dict[str, str]]:
    department = await make_department(session, "PWD_FLOW")
    await make_user(session, "flow@pwd.test", UserRole.TENDER_OFFICER, department)
    await make_user(session, "flow-eval@pwd.test", UserRole.EVALUATOR, department)
    flow = Flow(api, await auth(api, "flow@pwd.test"), factory, s3)
    await flow.start()
    return flow, await auth(api, "flow-eval@pwd.test")


async def test_upload_confirm_results(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, evaluator = await officer_flow(api, db_session, session_factory, test_storage)

    # 1. Files can be uploaded before any checklist exists.
    untyped = await flow.upload(None)
    licence = await flow.upload("electrical_contractor_licence")
    receipt = await flow.upload("emd_receipt")

    # 2. The draft is filled from the tender record and the template; gaps stay empty.
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    by_code = {c["code"]: c for c in draft}
    assert by_code["EMD"]["params"]["required_amount"] == 134600
    assert by_code["REG"]["params"]["required_class"] == "A"
    assert by_code["REG"]["needs_verification"] is True
    assert by_code["FEE"]["params"]["required_amount"] is None
    again = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    assert [c["id"] for c in again] == [c["id"] for c in draft]

    confirm = f"{flow.bid}/evaluation/confirm"
    values = {
        "FEE": {"required_amount": 0},
        "EMD": {"required_amount": 38100, "exemption_allowed": "no"},
    }
    body = flow.items(draft, **values)
    no_type = await flow.call("POST", confirm, body)
    assert no_type.status_code == 409 and "type of every file" in no_type.json()["detail"]
    await flow.ok(
        "PUT", f"{flow.bid}/documents/{untyped['id']}/type", {"doc_type": "technical_other"}
    )
    assert (await flow.call("POST", confirm, body, evaluator)).status_code == 403
    incomplete = await flow.call("POST", confirm, flow.items(draft))
    assert incomplete.status_code == 422 and "Tender fee" in incomplete.json()["detail"]
    assert (await flow.ok("GET", f"{flow.tender}/criteria/checklist")) is None
    stale = {**body, "items": body["items"][:-1]}
    assert (await flow.call("POST", confirm, stale)).status_code == 409

    # 3. Confirming verifies straight away.
    results = {r["code"]: r for r in (await flow.ok("POST", confirm, body))["results"]}
    assert {code: r["system_status"] for code, r in results.items()} == {
        "LICENCE": "UNCLEAR",
        "REG": "NOT_MET",
        "FEE": "NOT_APPLICABLE",
        "EMD": "UNCLEAR",
        "WORK": "NOT_MET",
    }
    asked = {(q["document_id"], q["field"]) for q in results["EMD"]["details"]["questions"]}
    assert asked == {
        (receipt["id"], "payment_confirmed"),
        (receipt["id"], "paid_amount_inr"),
        (receipt["id"], "paid_at"),
    }

    # The officer answers, in two goes: the second answer keeps the first.
    facts = f"{flow.bid}/documents/{receipt['id']}/facts"
    await flow.ok("PUT", facts, {"payment_confirmed": True, "paid_amount_inr": "30000"})
    await flow.ok("PUT", facts, {"paid_at": "2026-11-25T11:45:00+05:30"})
    await flow.ok(
        "PUT", f"{flow.bid}/documents/{licence['id']}/facts", {"valid_upto": "2028-03-31"}
    )
    decide = f"{flow.bid}/evaluation/{results['EMD']['criterion_id']}"
    assert (await flow.call("PUT", decide, {"status": "NOT_MET"})).status_code == 409
    run = f"{flow.bid}/evaluation/run"
    results = {
        r["code"]: r for r in (await flow.ok("POST", run, {"documents_complete": True}))["results"]
    }
    assert results["LICENCE"]["system_status"] == "MET"
    assert results["EMD"]["system_status"] == "NOT_MET"
    assert results["EMD"]["system_reason"] == "Found Rs. 30,000, required Rs. 38,100"
    assert (await flow.call("PUT", decide, {"status": "NOT_MET"}, evaluator)).status_code == 403
    await flow.ok("POST", f"{flow.bid}/evaluation/accept-all", {})
    # A fail is never accepted by the one click for everything.
    assert (await flow.call("POST", f"{flow.bid}/evaluation/finalize")).status_code == 409
    for failing in (r for r in results.values() if r["system_status"] == "NOT_MET"):
        path = f"{flow.bid}/evaluation/{failing['criterion_id']}"
        await flow.ok("PUT", path, {"status": "NOT_MET"})
    final = await flow.ok("POST", f"{flow.bid}/evaluation/finalize")
    assert final["bid_status"] == "disqualified"

    # The next bidder gets the same checklist; changing it makes the first one stale.
    first = flow.bid
    await flow.add_bid("BID-2", "Second Electricals")
    await flow.upload("electrical_contractor_licence")
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    confirm = f"{flow.bid}/evaluation/confirm"
    assert (await flow.ok("POST", confirm, flow.items(draft)))["checklist_version"] == 1
    assert len((await flow.ok("GET", f"{first}/evaluation"))["results"]) == 5
    changed = flow.items(draft, EMD={"required_amount": 25000})
    assert (await flow.ok("POST", confirm, changed))["checklist_version"] == 2
    assert (await flow.ok("GET", f"{first}/evaluation"))["results"] == []
    overview = await flow.ok("GET", f"{flow.tender}/evaluation")
    assert [len(b["results"]) for b in overview["bids"]] == [0, 5]

    price = await flow.ok("GET", f"{flow.tender}/price")
    assert price["can_rank"] is False
    assert "Re-verify bids" in price["rank_blocker"]

    blocked = await flow.call("POST", f"{flow.tender}/price/rank")
    assert blocked.status_code == 409
    assert "Re-verify bids" in blocked.json()["detail"]


async def test_ranked_bid_needs_review_after_upload(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await flow.upload("electrical_contractor_licence")
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    body = flow.items(
        draft,
        FEE={"required_amount": 0},
        EMD={"required_amount": 38100, "exemption_allowed": "no"},
    )
    verified = await flow.ok("POST", f"{flow.bid}/evaluation/confirm", body)
    for result in verified["results"]:
        if result["mandatory"]:
            await flow.ok(
                "PUT",
                f"{flow.bid}/evaluation/{result['criterion_id']}",
                {"status": "MET", "note": "Officer reviewed the synthetic evidence"},
            )

    final = await flow.ok("POST", f"{flow.bid}/evaluation/finalize")
    assert final["bid_status"] == "qualified"

    bid_id = flow.bid.rsplit("/", 1)[-1]
    boq = SAMPLE_TENDER / "bidders/B1_suryaprakash/financial/boq_quoted.xlsx"
    uploaded = await api.post(
        f"{flow.tender}/price/bids/{bid_id}/boq",
        headers=flow.headers,
        files={"file": (boq.name, boq.read_bytes())},
    )
    uploaded.raise_for_status()
    ranked = await flow.ok("POST", f"{flow.tender}/price/rank")
    assert ranked["ranking"]["stale"] is False
    assert ranked["ranking"]["order"][0]["bid_id"] == bid_id

    comparative_url = f"{flow.tender}/price/comparative"
    report_url = f"{flow.tender}/evaluation/report"
    office = {"office": "Test Office"}
    report_body = {**office, "signatories": [{"role": "Officer", "name": "Test Officer"}]}

    (await flow.call("POST", comparative_url, office)).raise_for_status()
    report = await flow.call("POST", report_url, report_body)
    assert "DRAFT-" not in report.raise_for_status().headers["content-disposition"]

    await flow.upload("technical_other")
    stale = await flow.ok("GET", f"{flow.tender}/price")
    assert stale["ranking"]["stale"] is True
    comparative = await flow.call("POST", comparative_url, office)
    assert comparative.status_code == 409

    report = await flow.call("POST", report_url, report_body)
    assert "DRAFT-" in report.raise_for_status().headers["content-disposition"]

    # Verified and finalised again: the same bidder qualifies, but on other papers than the
    # ranking was made from. The ranking stays stale until the officer ranks again.
    await flow.ok("POST", f"{flow.bid}/evaluation/run", {"documents_complete": True})
    evaluation = await flow.ok("GET", f"{flow.bid}/evaluation")
    for result in evaluation["results"]:
        if result["mandatory"] and result["system_changed_since_decision"]:
            await flow.ok(
                "PUT",
                f"{flow.bid}/evaluation/{result['criterion_id']}",
                {"status": "MET", "note": "Officer reviewed the added evidence"},
            )
    again = await flow.ok("POST", f"{flow.bid}/evaluation/finalize")
    assert again["bid_status"] == "qualified"
    price = await flow.ok("GET", f"{flow.tender}/price")
    assert price["ranking"]["order"][0]["bid_id"] == bid_id
    assert price["ranking"]["stale"] is True
    assert (await flow.call("POST", comparative_url, office)).status_code == 409

    reopen = {"reason": "The bidder's papers were verified again"}
    assert (await flow.ok("POST", f"{flow.tender}/price/reopen", reopen))["can_rank"] is True
    ranked = await flow.ok("POST", f"{flow.tender}/price/rank")
    assert ranked["ranking"]["stale"] is False
    (await flow.call("POST", comparative_url, office)).raise_for_status()

    # A ranking saved before revisions were kept: current until a bid is finalised after it.
    tender_row = await db_session.get(Tender, uuid.UUID(flow.tender.rsplit("/", 1)[-1]))
    assert tender_row is not None

    async def saved_at(at: datetime) -> bool:
        saved = tender_row.details["price"]
        old = {k: v for k, v in saved["ranked"].items() if k != "technical_revision"}
        old["at"] = at.isoformat()
        tender_row.details = {**tender_row.details, "price": {**saved, "ranked": old}}
        await db_session.commit()
        return bool((await flow.ok("GET", f"{flow.tender}/price"))["ranking"]["stale"])

    assert await saved_at(datetime.now(UTC) + timedelta(minutes=1)) is False
    assert await saved_at(datetime.now(UTC) - timedelta(days=1)) is True

    history = await db_session.scalars(
        select(AuditLog.action).where(AuditLog.action.like("price.%"))
    )
    assert sorted(history) == [
        "price.boq_uploaded",
        "price.comparative_downloaded",
        "price.comparative_downloaded",
        "price.ranked",
        "price.ranked",
        "price.reopened",
    ]


async def test_a_file_stays_usable_when_the_ai_fails(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    document = await flow.upload("technical_other")
    ai.client = FakeLLM()  # has no answers, so every call fails
    changed = await flow.ok(
        "PUT", f"{flow.bid}/documents/{document['id']}/type", {"doc_type": "emd_receipt"}
    )
    assert changed["quality"]["ai_status"] == "queued"
    assert (
        await flow.call(
            "PUT", f"{flow.bid}/documents/{document['id']}/type", {"doc_type": "emd_exemption"}
        )
    ).status_code == 409
    assert await flow.run(str(queue.job_ids[-1]), ai.client) is JobStatus.FAILED
    row = await db_session.get(Document, uuid.UUID(document["id"]))
    assert row is not None
    await db_session.refresh(row)
    assert row.status is DocumentStatus.PROCESSED
    assert row.quality["ai_status"] == "failed"


async def test_the_notice_fills_the_checklist(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    uploaded = await api.post(
        f"{flow.tender}/documents",
        headers=flow.headers,
        data={"doc_type": "nit"},
        files={"file": ("nit.pdf", NIT_PDF.read_bytes(), "application/pdf")},
    )
    await flow.run(uploaded.raise_for_status().json()["job_id"])

    def found(value: Any, confidence: float = 0.9) -> dict[str, Any]:
        return {"value": value, "page": 2, "quote": str(value), "confidence": confidence}

    ai.client = FakeLLM(
        answers={
            "read_checklist_values": {
                "tender_fee__required_amount": found(590),
                "earnest_money__exemption_allowed": found("Yes"),
                "pwd_registration__required_class": found("Class B"),
                "verified_experience__one_work_percent": found(80, 0.2),  # unsure: not used
                "verified_experience__two_works_percent": found(500),  # impossible: not used
            }
        }
    )
    draft = {c["code"]: c for c in await flow.ok("POST", f"{flow.tender}/criteria/prepare")}
    assert draft["FEE"]["params"]["required_amount"] == 590
    assert draft["FEE"]["source"] == "nit_ai"
    assert draft["FEE"]["nit_evidence"]["page"] == 2
    assert draft["EMD"]["params"]["exemption_allowed"] == "yes"
    assert draft["REG"]["params"]["required_class"] == "B"
    assert draft["REG"]["needs_verification"] is False
    assert draft["WORK"]["params"]["one_work_percent"] == 40
    assert draft["WORK"]["params"]["two_works_percent"] == 30
