"""Feature A: AI "similar work" judgement for C4, and criteria read from the NIT.
The AI is always faked here."""

import io
import uuid
from datetime import date
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.criteria.checks import TenderFacts
from app.criteria.rules import BidFacts, DocFacts, evaluate
from app.criteria.template import load_template
from app.infrastructure.ai.llm import FakeLLM
from app.infrastructure.storage.s3 import Storage
from app.models import Criterion, Document, JobStatus, ResultStatus, Tender, TenderStatus
from app.pipelines.nit_criteria import nit_schema, plan_criteria
from app.pipelines.similar_work import judge_similar_works
from app.workers.runner import run_job
from tests.conftest import AIBox, RecordingQueue
from tests.helpers import NIT_PDF, make_department

DEFINITION = "internal and/or external electrification of buildings"
TEMPLATE = load_template("pwd_electrical")
assert TEMPLATE is not None
TENDER = TenderFacts(Decimal("13454500.00"), date(2026, 12, 15), 12)
C4_PARAMS = {
    "one_work_percent": 40,
    "two_works_percent": 30,
    "three_works_percent": 20,
    "similar_work_lookback_years": 5,
    "similar_work_definition": DEFINITION,
}


def f(value: Any, confidence: float = 0.95) -> dict[str, Any]:
    return {"value": value, "page": 1, "quote": str(value), "confidence": confidence}


def work(name: str, judgement: dict[str, Any] | None = None) -> DocFacts:
    return DocFacts(
        "w1",
        "work.pdf",
        "work_completion_certificate",
        {
            "name_of_work": f(name),
            "completed_value_inr": f(6000000),
            "completion_date": f("2024-08-01"),
            "client": f("PWD Nashik"),
        },
        True,
        similar_work=judgement,
    )


def c4(doc: DocFacts) -> Any:
    bid = BidFacts("Test Firm", "ZZZCS0001A", [doc])
    return evaluate("similar_works", C4_PARAMS, TENDER, bid, low_confidence=0.6)


def judged(similar: bool, confidence: float = 0.9, definition: str = DEFINITION) -> dict[str, Any]:
    return {
        "similar": similar,
        "confidence": confidence,
        "reason": "test reason",
        "definition": definition,
        "model": "fake",
    }


# --- C4: the rule uses the AI's judgement ---------------------------------------------------


def test_ai_can_reject_a_work_the_keyword_rule_would_accept() -> None:
    doc = work("Electrification of National Highway 160, km 20-45", judged(False))
    outcome = c4(doc)
    assert outcome.status is ResultStatus.NOT_MET
    assert "test reason" in outcome.details["not_counted"][0]


def test_ai_can_accept_a_work_the_keyword_rule_would_reject() -> None:
    doc = work("Internal wiring, lighting and panels of Civil Hospital, Nashik", judged(True))
    outcome = c4(doc)
    assert outcome.status is ResultStatus.MET
    assert outcome.details["works"][0]["similar_by"] == "ai"


def test_unsure_ai_makes_it_unclear() -> None:
    outcome = c4(work("Electrical works, Phase 2", judged(True, confidence=0.3)))
    assert outcome.status is ResultStatus.UNCLEAR
    assert "AI is unsure" in outcome.reason


def test_answer_for_another_definition_is_ignored() -> None:
    doc = work("Road resurfacing", judged(True, definition="roads and bridges"))
    outcome = c4(doc)  # falls back to the keyword rule for THIS tender's definition
    assert outcome.status is ResultStatus.NOT_MET
    assert "keyword rule" in outcome.details["not_counted"][0]


# --- asking the AI, once ---------------------------------------------------------------------


async def test_judgements_are_cached_per_definition(db_session: AsyncSession) -> None:
    department = await make_department(db_session, "SW")
    tender = Tender(
        department_id=department.id,
        reference_no="T-SW",
        title="t",
        work_category="pwd_electrical",
        estimated_cost=1,
    )
    document = Document(
        tender=tender,
        original_filename="w.pdf",
        storage_key=f"k/{uuid.uuid4()}",
        content_type="application/pdf",
        size_bytes=1,
        sha256="0" * 64,
        extracted={
            "doc_type": "work_completion_certificate",
            "fields": {"name_of_work": f("Electrification of school")},
        },
    )
    criterion = Criterion(
        code="C4", title="Similar", check="similar_works", method="llm+rule", params=C4_PARAMS
    )
    llm = FakeLLM(
        answers={
            "judge_similar_work": {
                "similar": True,
                "confidence": 0.9,
                "reason": "a school building",
            }
        }
    )

    def facts() -> list[BidFacts]:
        return [
            BidFacts(
                "x",
                None,
                [
                    DocFacts(
                        str(document.id),
                        "w.pdf",
                        "work_completion_certificate",
                        document.extracted["fields"],
                        True,
                        document.extracted.get("similar_work"),
                    )
                ],
            )
        ]

    db_session.add(document)
    await db_session.flush()
    assert await judge_similar_works(db_session, llm, [criterion], facts()) == 1
    assert document.extracted["similar_work"]["reason"] == "a school building"
    assert await judge_similar_works(db_session, llm, [criterion], facts()) == 0  # cached

    criterion.params = {**C4_PARAMS, "similar_work_definition": "buildings only, new"}
    assert await judge_similar_works(db_session, llm, [criterion], facts()) == 1  # asked again
    assert len(llm.calls) == 2


async def test_ai_failure_does_not_break_the_evaluation(db_session: AsyncSession) -> None:
    criterion = Criterion(
        code="C4", title="Similar", check="similar_works", method="llm+rule", params=C4_PARAMS
    )
    bid = BidFacts("x", None, [work("Electrification of school")])
    failing = FakeLLM(answers={})  # every call raises
    assert await judge_similar_works(db_session, failing, [criterion], [bid]) == 0


# --- NIT: schema and merging with the template ------------------------------------------------


def test_nit_schema_asks_each_criterion_for_its_own_figures() -> None:
    assert TEMPLATE is not None
    schema = nit_schema(TEMPLATE)
    criteria = schema["properties"]["criteria"]["properties"]
    assert set(criteria["C3"]["properties"]["params"]["properties"]) == {
        "percent_of_estimated_cost",
        "turnover_years",
    }
    assert "similar_work_definition" in criteria["C4"]["properties"]["params"]["properties"]


def nit_answer(**changes: dict[str, Any]) -> dict[str, Any]:
    """A complete, confident answer that matches the template; `changes` overrides criteria."""
    assert TEMPLATE is not None
    criteria = {}
    for c in TEMPLATE.criteria:
        params = {
            k: TEMPLATE.params_for(c).get(k)
            for k in nit_schema(TEMPLATE)["properties"]["criteria"]["properties"][c.code][
                "properties"
            ]["params"]["properties"]
        }
        if c.code == "C4":
            params["similar_work_definition"] = DEFINITION
        criteria[c.code] = {
            "present": True,
            "page": 1,
            "quote": c.title,
            "confidence": 0.95,
            "params": params,
            **changes.get(c.code, {}),
        }
    return {
        "tender": {
            "name_of_work": f("Electrification of SDO building"),
            "estimated_cost_inr": f(13454500),
            "emd_inr": f(134600),
            "completion_months": f(12),
            "bid_submission_end_date": f("2026-12-15"),
        },
        "criteria": criteria,
        "additional_criteria": [],
        "issues": [],
    }


RECORD = {
    "estimated_cost_inr": Decimal("13454500.00"),
    "emd_inr": Decimal("134600.00"),
    "completion_months": 12,
    "bid_end": "2026-12-15",
}


def by_code(plan: Any) -> dict[str, Any]:
    return {p.code: p for p in plan.criteria}


def test_nit_figures_replace_template_defaults() -> None:
    assert TEMPLATE is not None
    answer = nit_answer(C3={"params": {"percent_of_estimated_cost": 40, "turnover_years": 3}})
    plan = by_code(plan_criteria(answer, TEMPLATE, 0.6, RECORD))
    assert plan["C3"].params["percent_of_estimated_cost"] == 40
    assert plan["C3"].evidence["from_nit"] == ["percent_of_estimated_cost", "turnover_years"]
    assert plan["C4"].params["similar_work_definition"] == DEFINITION
    assert not plan["C3"].needs_verification  # read clearly from the NIT


def test_unsure_or_invalid_figures_keep_the_template_and_are_flagged() -> None:
    assert TEMPLATE is not None
    answer = nit_answer(
        C3={"confidence": 0.3, "params": {"percent_of_estimated_cost": 40, "turnover_years": 3}},
        C5={"params": {"M": -2}},  # not a usable multiplier
    )
    result = plan_criteria(answer, TEMPLATE, 0.6, RECORD)
    plan = by_code(result)
    assert plan["C3"].params["percent_of_estimated_cost"] == 50  # template value kept
    assert plan["C3"].needs_verification
    assert plan["C5"].params["M"] == 2.5
    assert "C5: NIT value M=-2 is not usable" in result.issues


def test_missing_and_extra_criteria() -> None:
    assert TEMPLATE is not None
    answer = nit_answer(C8={"present": False, "params": {}})
    answer["additional_criteria"] = [
        {"title": "Site visit certificate", "text": "Bidders shall visit the site.", "page": 2}
    ]
    result = plan_criteria(answer, TEMPLATE, 0.6, RECORD)
    codes = [p.code for p in result.criteria]
    assert "C8" not in codes and result.not_in_nit == [
        "C8 Electrical Supervisor Certificate of Competency"
    ]
    extra = result.criteria[-1]
    assert (extra.code, extra.check, extra.needs_verification) == ("C9", None, True)


def test_nit_and_record_mismatch_is_reported_not_changed() -> None:
    assert TEMPLATE is not None
    answer = nit_answer()
    answer["tender"]["estimated_cost_inr"] = f(14000000)
    result = plan_criteria(answer, TEMPLATE, 0.6, RECORD)
    assert result.mismatches == [
        "NIT estimated cost is Rs. 1,40,00,000 (page 1) but the tender record has Rs. 1,34,54,500"
    ]


# --- the endpoint and the job -----------------------------------------------------------------


@pytest.fixture
async def nit_tender(api: httpx.AsyncClient, db_session: AsyncSession) -> dict[str, Any]:
    from app.models import UserRole
    from tests.helpers import TENDER_BODY, auth, make_department, make_user

    pwd = await make_department(db_session, "PWD_ELECTRICAL")
    await make_user(db_session, "officer@pwd.test", UserRole.TENDER_OFFICER, pwd)
    officer = await auth(api, "officer@pwd.test")
    body = {**TENDER_BODY, "bid_submission_end": "2026-12-15T17:00:00+05:30"}
    tender = (await api.post("/api/v1/tenders", json=body, headers=officer)).json()
    base = f"/api/v1/tenders/{tender['id']}"
    upload = await api.post(
        f"{base}/documents",
        headers=officer,
        data={"doc_type": "nit"},
        files={"file": ("nit.pdf", io.BytesIO(NIT_PDF.read_bytes()), "application/pdf")},
    )
    assert upload.status_code == 201
    return {"base": base, "officer": officer, "tender_id": tender["id"]}


async def test_reading_the_nit_sets_the_criteria(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    nit_tender: dict[str, Any],
    queue: RecordingQueue,
    session_factory: Any,
    test_storage: Storage,
    ai: AIBox,
) -> None:
    ai.client = FakeLLM()  # AI is on (whatever .env says); the job gets its own answers below
    started = await api.post(
        f"{nit_tender['base']}/criteria/from-nit", headers=nit_tender["officer"]
    )
    assert started.status_code == 202, started.text
    job_id = uuid.UUID(started.json()["job_id"])
    assert job_id in queue.job_ids

    answer = nit_answer(C3={"params": {"percent_of_estimated_cost": 40, "turnover_years": 3}})
    llm = FakeLLM(answers={"read_nit_criteria": answer})
    assert await run_job(job_id, session_factory, test_storage, RecordingQueue(), llm) is (
        JobStatus.SUCCEEDED
    )

    criteria = (
        await api.get(f"{nit_tender['base']}/criteria", headers=nit_tender["officer"])
    ).json()
    c3 = next(c for c in criteria if c["code"] == "C3")
    assert c3["source"] == "nit_ai"
    assert c3["thresholds"]["min_average_turnover_inr"] == "5381800.00"  # 40% from the NIT
    assert c3["nit_evidence"]["page"] == 1
    job = (await api.get(f"/api/v1/jobs/{job_id}", headers=nit_tender["officer"])).json()
    assert job["result"]["mismatches"] == []  # officers can follow the job via the tender


async def test_nit_reading_refused_once_locked_or_ai_off(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    nit_tender: dict[str, Any],
    ai: AIBox,
) -> None:
    url = f"{nit_tender['base']}/criteria/from-nit"
    ai.client = None  # AI off
    off = await api.post(url, headers=nit_tender["officer"])
    assert off.status_code == 409 and "AI is disabled" in off.text

    ai.client = FakeLLM()  # AI on: now only the lock refuses
    tender = await db_session.get(Tender, nit_tender["tender_id"])
    assert tender is not None
    tender.status = TenderStatus.UNDER_EVALUATION
    await db_session.flush()
    locked = await api.post(url, headers=nit_tender["officer"])
    assert locked.status_code == 409 and "AI is disabled" not in locked.text


# --- the whole evaluation with the (fake) AI judge --------------------------------------------


async def test_evaluation_uses_the_ai_judgement(
    api: httpx.AsyncClient, db_session: AsyncSession, ai: AIBox
) -> None:
    from app.models import UserRole
    from tests.helpers import TENDER_BODY, auth, make_department, make_user
    from tests.test_evaluation import GOLDEN, add_golden_bid

    pwd = await make_department(db_session, "PWD_ELECTRICAL")
    await make_user(db_session, "officer@pwd.test", UserRole.TENDER_OFFICER, pwd)
    officer = await auth(api, "officer@pwd.test")
    body = {**TENDER_BODY, "bid_submission_end": "2026-12-15T17:00:00+05:30"}
    tender = (await api.post("/api/v1/tenders", json=body, headers=officer)).json()
    base = f"/api/v1/tenders/{tender['id']}"
    await api.post(f"{base}/criteria/from-template", headers=officer)
    await add_golden_bid(db_session, uuid.UUID(tender["id"]), "B1")

    # the AI says B1's only work is NOT similar: B1 must then fail C4
    ai.client = FakeLLM(
        answers={
            "judge_similar_work": {
                "similar": False,
                "confidence": 0.9,
                "reason": "a court is not in scope (test)",
            }
        }
    )
    result = (await api.post(f"{base}/evaluation/start", headers=officer)).json()
    b1 = result["bids"][0]
    c4_result = next(r for r in b1["results"] if r["code"] == "C4")
    assert c4_result["system_status"] == "NOT_MET"
    assert "a court is not in scope" in c4_result["details"]["not_counted"][0]
    assert b1["suggested"] == "DISQUALIFIED" and GOLDEN["bidders"]["B1"]["overall"] == "QUALIFIED"
    judged_doc = await db_session.scalar(
        select(Document).where(Document.original_filename == "07_work_1.pdf")
    )
    assert judged_doc is not None and judged_doc.extracted["similar_work"]["similar"] is False


def test_class_written_as_words_is_normalised() -> None:
    assert TEMPLATE is not None
    answer = nit_answer(C2={"params": {"required_class": "Class A"}})
    plan = by_code(plan_criteria(answer, TEMPLATE, 0.6, RECORD))
    assert plan["C2"].params["required_class"] == "A"
    assert plan["C2"].evidence["from_nit"] == ["required_class"]


def test_pwd_rule_accepts_class_in_any_wording() -> None:
    bid = BidFacts(
        "x",
        None,
        [
            DocFacts(
                "d",
                "pwd.pdf",
                "pwd_registration_certificate",
                {"category": f("Electrical"), "class": f("Class-A"), "valid_upto": f("2029-01-01")},
                True,
            )
        ],
    )
    outcome = evaluate("pwd_registration", {"required_class": "A"}, TENDER, bid, 0.6)
    assert outcome.status is ResultStatus.MET
