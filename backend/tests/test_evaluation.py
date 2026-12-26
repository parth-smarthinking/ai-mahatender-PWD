"""The evaluation assistant: rules, the five golden bidders end to end, and officer decisions.

The bidders' documents are created with `extracted` facts taken from the golden answers, as if
the AI had read them, so these tests check the rules and workflow without calling any AI.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import httpx
import pytest
import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.criteria.checks import TenderFacts
from app.criteria.rules import BidFacts, DocFacts, evaluate, last_financial_years
from app.models import (
    AuditLog,
    Bid,
    Company,
    Document,
    ResultStatus,
    Tender,
    TenderStatus,
    UserRole,
)
from app.modules.tenders.facts import tender_facts
from tests.helpers import SAMPLE_TENDER, TENDER_BODY, auth, make_department, make_user

GOLDEN = yaml.safe_load(
    (SAMPLE_TENDER.parents[2] / "samples/expected/PWDE-2026-001.expected.yaml").read_text()
)
TENDER = TenderFacts(Decimal("13454500.00"), date(2026, 12, 15), 12)


def f(value: Any, confidence: float = 0.95, page: int = 1) -> dict[str, Any]:
    return {"value": value, "page": page, "quote": str(value), "confidence": confidence}


def golden_documents(code: str) -> list[tuple[str, str, dict[str, dict[str, Any]]]]:
    """(filename, doc_type, fields) for a golden bidder, as the AI would have read them."""
    b = GOLDEN["bidders"][code]
    c = b["criteria"]
    docs = [
        (
            "01_licence.pdf",
            "electrical_contractor_licence",
            {"valid_upto": f(c["C1"]["valid_upto"])},
        ),
        (
            "02_pwd.pdf",
            "pwd_registration_certificate",
            {
                "category": f(c["C2"]["category"]),
                "class": f(c["C2"]["class"]),
                "valid_upto": f("2029-03-31"),
            },
        ),
        (
            "03_supervisor.pdf",
            "supervisor_competency_certificate",
            {"valid_upto": f("2028-06-30"), "supervisor_name": f(c["C8"]["supervisor"])},
        ),
        ("04_gst.pdf", "gst_registration_certificate", {"gstin": f(c["C6"]["gstin"])}),
        ("05_pan.pdf", "pan_details", {"pan": f(c["C7"]["pan"]), "name": f(b["name"])}),
        (
            "06_turnover.pdf",
            "turnover_ca_certificate",
            {"turnover_by_fy": f({str(k): v for k, v in c["C3"]["turnover_by_fy"].items()})},
        ),
        (
            "08_capacity.pdf",
            "bid_capacity_statement",
            {"max_turnover_inr": f(c["C5"]["A"]), "total_commitments_inr": f(c["C5"]["B"])},
        ),
    ]
    works = c["C4"].get("works")
    if works:
        for i, w in enumerate(works, start=1):
            docs.append(
                (
                    f"07_work_{i}.pdf",
                    "work_completion_certificate",
                    {
                        "name_of_work": f(w["name"]),
                        "completed_value_inr": f(w["value"]),
                        "completion_date": f(str(w["completed"])),
                    },
                )
            )
    else:  # B4: the certificate is a blurry scan, read with low confidence
        docs.append(
            (
                "07_work_1.pdf",
                "work_completion_certificate",
                {
                    "name_of_work": f(None, 0.1),
                    "completed_value_inr": f(None, 0.1),
                    "completion_date": f(None, 0.1),
                },
            )
        )
    return docs


async def add_golden_bid(session: AsyncSession, tender_id: uuid.UUID, code: str) -> Bid:
    b = GOLDEN["bidders"][code]
    company = Company(name=b["name"], pan=b["criteria"]["C7"]["pan"])
    bid = Bid(tender_id=tender_id, company=company)
    session.add(bid)
    await session.flush()
    for filename, doc_type, fields in golden_documents(code):
        session.add(
            Document(
                tender_id=tender_id,
                bid_id=bid.id,
                original_filename=filename,
                storage_key=f"test/{uuid.uuid4()}",
                content_type="application/pdf",
                size_bytes=1,
                sha256="0" * 64,
                extracted={"doc_type": doc_type, "fields": fields, "issues": []},
            )
        )
    await session.flush()
    return bid


@pytest.fixture
async def world(api: httpx.AsyncClient, db_session: AsyncSession) -> dict[str, Any]:
    pwd = await make_department(db_session, "PWD_ELECTRICAL")
    await make_user(db_session, "officer@pwd.test", UserRole.TENDER_OFFICER, pwd)
    await make_user(db_session, "evaluator@pwd.test", UserRole.EVALUATOR, pwd)
    officer = await auth(api, "officer@pwd.test")
    body = {**TENDER_BODY, "bid_submission_end": "2026-12-15T17:00:00+05:30"}
    tender = (await api.post("/api/v1/tenders", json=body, headers=officer)).json()
    base = f"/api/v1/tenders/{tender['id']}"
    await api.post(f"{base}/criteria/from-template", headers=officer)
    bids = {
        code: await add_golden_bid(db_session, uuid.UUID(tender["id"]), code)
        for code in GOLDEN["bidders"]
    }
    return {
        "base": base,
        "tender_id": tender["id"],
        "officer": officer,
        "evaluator": await auth(api, "evaluator@pwd.test"),
        "bids": bids,
    }


async def start(api: httpx.AsyncClient, world: dict[str, Any]) -> dict[str, Any]:
    response = await api.post(f"{world['base']}/evaluation/start", headers=world["officer"])
    assert response.status_code == 200, response.text
    return {b["company"]: b for b in response.json()["bids"]}


# --- the five golden bidders -------------------------------------------------------------


async def test_all_five_bidders_match_the_golden_answers(
    api: httpx.AsyncClient, world: dict[str, Any]
) -> None:
    by_company = await start(api, world)
    for code, golden in GOLDEN["bidders"].items():
        bid = by_company[golden["name"]]
        statuses = {r["code"]: r["system_status"] for r in bid["results"]}
        expected = {c: v["status"] for c, v in golden["criteria"].items()}
        assert statuses == expected, f"{code}: {statuses} != {expected}"
        assert bid["suggested"] == golden["overall"], code
        assert sorted(bid["failing"] + bid["unclear"]) == sorted(golden["failing_criteria"]), code


async def test_results_explain_themselves(api: httpx.AsyncClient, world: dict[str, Any]) -> None:
    by_company = await start(api, world)
    b2 = {r["code"]: r for r in by_company[GOLDEN["bidders"]["B2"]["name"]]["results"]}
    c3 = b2["C3"]
    assert c3["system_reason"] == "Average Rs. 58,00,000 is below the required Rs. 67,27,250"
    assert c3["details"]["years"] == ["2023-24", "2024-25", "2025-26"]
    assert c3["evidence"][0]["filename"] == "06_turnover.pdf"  # where the number came from

    b5 = {r["code"]: r for r in by_company[GOLDEN["bidders"]["B5"]["name"]]["results"]}
    assert b5["C4"]["details"]["route"] == "two_works"
    assert b5["C5"]["details"]["bid_capacity"] == "10250000"  # 2.5 x 1.05 cr x 1 - 1.6 cr

    b4 = {r["code"]: r for r in by_company[GOLDEN["bidders"]["B4"]["name"]]["results"]}
    assert "not clearly readable" in b4["C4"]["system_reason"]


# --- rules on their own ------------------------------------------------------------------


def facts(*docs: tuple[str, dict[str, dict[str, Any]]], pan: str | None = "ZZZCS0001A") -> BidFacts:
    return BidFacts(
        company_name="Suryaprakash Electricals Pvt. Ltd.",
        company_pan=pan,
        documents=[DocFacts(f"d{i}", f"{t}.pdf", t, fl, True) for i, (t, fl) in enumerate(docs)],
    )


def run(check: str, params: dict[str, Any], bid: BidFacts, tender: TenderFacts = TENDER) -> Any:
    return evaluate(check, params, tender, bid, low_confidence=0.6)


def test_missing_document_is_unclear_not_a_disqualification() -> None:
    outcome = run("licence_valid", {}, facts())
    assert outcome.status is ResultStatus.UNCLEAR
    assert "No Electrical contractor licence found" in outcome.reason


def test_low_confidence_value_is_unclear() -> None:
    bid = facts(("electrical_contractor_licence", {"valid_upto": f("2028-03-31", 0.4)}))
    assert run("licence_valid", {}, bid).status is ResultStatus.UNCLEAR


def test_month_year_dates_are_unclear() -> None:
    bid = facts(("electrical_contractor_licence", {"valid_upto": f("Mar 2027")}))
    assert "not a full date" in run("licence_valid", {}, bid).reason


def test_class_below_requirement_fails() -> None:
    bid = facts(
        (
            "pwd_registration_certificate",
            {"category": f("Electrical"), "class": f("Class B"), "valid_upto": f("2029-01-01")},
        )
    )
    outcome = run("pwd_registration", {"required_class": "A"}, bid)
    assert outcome.status is ResultStatus.NOT_MET
    assert "class B is below the required class A" in outcome.reason


def test_missing_turnover_year_is_unclear() -> None:
    bid = facts(
        ("turnover_ca_certificate", {"turnover_by_fy": f({"2023-24": 9000000, "2024-25": 9500000})})
    )
    outcome = run("average_turnover", {"percent_of_estimated_cost": 50}, bid)
    assert outcome.status is ResultStatus.UNCLEAR
    assert "2025-26" in outcome.reason


def test_financial_years_follow_the_april_to_march_year() -> None:
    assert last_financial_years(date(2026, 12, 15), 3) == ["2023-24", "2024-25", "2025-26"]
    assert last_financial_years(date(2026, 2, 10), 3) == ["2022-23", "2023-24", "2024-25"]


def test_old_or_dissimilar_works_do_not_count_but_three_works_can() -> None:
    params = {
        "one_work_percent": 40,
        "two_works_percent": 30,
        "three_works_percent": 20,
        "similar_work_lookback_years": 5,
    }
    works = [
        ("Electrification of school A", 3000000, "2024-01-10"),
        ("Electrification of school B", 3000000, "2023-05-10"),
        ("Electrification of school C", 2800000, "2022-07-01"),
        ("Electrification of old hall", 9000000, "2019-01-01"),  # too old
        ("Road resurfacing", 9000000, "2025-01-01"),  # not similar
    ]
    bid = facts(
        *[
            (
                "work_completion_certificate",
                {"name_of_work": f(n), "completed_value_inr": f(v), "completion_date": f(d)},
            )
            for n, v, d in works
        ]
    )
    outcome = run("similar_works", params, bid)
    assert outcome.status is ResultStatus.MET
    assert outcome.details["route"] == "three_works"
    assert len(outcome.details["not_counted"]) == 2


def test_gstin_must_contain_the_bidders_pan() -> None:
    bid = facts(("gst_registration_certificate", {"gstin": f("27ZZZFG0002B1Z5")}))
    outcome = run("gst_registration", {}, bid)
    assert outcome.status is ResultStatus.NOT_MET
    assert "does not match" in outcome.reason


def test_pan_name_mismatch_asks_the_officer() -> None:
    bid = facts(("pan_details", {"pan": f("ZZZCS0001A"), "name": f("Suryaprakash Traders")}))
    assert run("pan", {}, bid).status is ResultStatus.UNCLEAR
    same = facts(
        (
            "pan_details",
            {"pan": f("ZZZCS0001A"), "name": f("M/s Suryaprakash Electricals Private Limited")},
        )
    )
    assert run("pan", {}, same).status is ResultStatus.MET  # same firm, different wording


def test_bid_end_date_is_taken_in_indian_time() -> None:
    tender = Tender(
        estimated_cost=Decimal(1),
        completion_months=12,
        bid_submission_end=datetime.fromisoformat("2026-12-15T02:00:00+05:30"),
    )
    # 02:00 IST on 15 Dec is 20:30 UTC on 14 Dec; the rule must still use the 15th
    assert tender_facts(tender).bid_end == date(2026, 12, 15)


# --- the officer's part ------------------------------------------------------------------


def result_url(world: dict[str, Any], code: str, criterion_id: str = "") -> str:
    bid = world["bids"][code]
    return f"{world['base']}/bids/{bid.id}/evaluation" + (
        f"/{criterion_id}" if criterion_id else ""
    )


async def results(api: httpx.AsyncClient, world: dict[str, Any], code: str) -> dict[str, Any]:
    data = (await api.get(result_url(world, code), headers=world["officer"])).json()
    return {r["code"]: r for r in data["results"]}


async def test_overriding_needs_a_note_and_is_audited(
    api: httpx.AsyncClient, world: dict[str, Any], db_session: AsyncSession
) -> None:
    await start(api, world)
    c3 = (await results(api, world, "B2"))["C3"]
    url = result_url(world, "B2", c3["criterion_id"])
    no_note = await api.put(url, json={"status": "MET"}, headers=world["officer"])
    assert no_note.status_code == 422

    note = "CA issued a corrected certificate, verified on page 2"
    ok = await api.put(url, json={"status": "MET", "note": note}, headers=world["evaluator"])
    assert ok.status_code == 200
    assert ok.json()["final_status"] == "MET"
    assert ok.json()["system_status"] == "NOT_MET"  # both answers are kept
    entry = await db_session.scalar(select(AuditLog).where(AuditLog.action == "evaluation.decided"))
    assert entry is not None and entry.after is not None
    assert entry.after["system_status"] == "NOT_MET" and entry.after["officer_note"] == note


async def test_accept_all_leaves_unclear_for_a_person(
    api: httpx.AsyncClient, world: dict[str, Any]
) -> None:
    await start(api, world)
    response = await api.post(
        f"{result_url(world, 'B4')}/accept-all", json={}, headers=world["officer"]
    )
    assert response.json()["undecided"] == ["C4"]  # the blurry certificate still needs a look

    finalize = await api.post(f"{result_url(world, 'B4')}/finalize", headers=world["officer"])
    assert finalize.status_code == 409


async def test_finalize_sets_bid_results_and_completes_the_tender(
    api: httpx.AsyncClient, world: dict[str, Any], db_session: AsyncSession
) -> None:
    await start(api, world)
    officer = world["officer"]
    for code in ("B1", "B2", "B3", "B5"):
        await api.post(f"{result_url(world, code)}/accept-all", json={}, headers=officer)
        done = await api.post(f"{result_url(world, code)}/finalize", headers=officer)
        assert done.status_code == 200, done.text
    statuses = {
        code: (await db_session.get(Bid, bid.id)).status.value  # type: ignore[union-attr]
        for code, bid in world["bids"].items()
    }
    assert statuses == {
        "B1": "qualified",
        "B2": "disqualified",
        "B3": "disqualified",
        "B4": "under_evaluation",
        "B5": "disqualified",
    }

    # B4: the officer asks for a legible copy -> clarification requested
    c4 = (await results(api, world, "B4"))["C4"]
    await api.post(f"{result_url(world, 'B4')}/accept-all", json={}, headers=officer)
    await api.put(
        result_url(world, "B4", c4["criterion_id"]),
        json={"status": "UNCLEAR", "note": "Ask for a legible copy"},
        headers=officer,
    )
    final = await api.post(f"{result_url(world, 'B4')}/finalize", headers=officer)
    assert final.json()["bid_status"] == "clarification_requested"

    tender = await db_session.get(Tender, world["tender_id"])
    assert tender is not None
    assert tender.status is TenderStatus.UNDER_EVALUATION  # B4 is still open


async def test_rerun_keeps_decisions_and_flags_changes(
    api: httpx.AsyncClient, world: dict[str, Any], db_session: AsyncSession
) -> None:
    await start(api, world)
    c4 = (await results(api, world, "B4"))["C4"]
    await api.put(
        result_url(world, "B4", c4["criterion_id"]),
        json={"status": "UNCLEAR", "note": "Waiting for a clearer copy"},
        headers=world["officer"],
    )

    # a legible copy is uploaded and read
    document = await db_session.scalar(
        select(Document).where(
            Document.bid_id == world["bids"]["B4"].id, Document.original_filename == "07_work_1.pdf"
        )
    )
    assert document is not None
    document.extracted = {
        "doc_type": "work_completion_certificate",
        "issues": [],
        "fields": {
            "name_of_work": f("Electrification of Tehsil office, Sinnar"),
            "completed_value_inr": f(6000000),
            "completion_date": f("2024-08-01"),
        },
    }
    await db_session.flush()

    await api.post(f"{world['base']}/evaluation/rerun", headers=world["officer"])
    after = (await results(api, world, "B4"))["C4"]
    assert after["system_status"] == "MET"
    assert after["officer_status"] == "UNCLEAR"  # the officer's decision was kept...
    assert after["system_changed_since_decision"] is True  # ...and flagged for a second look


async def test_who_may_do_what(api: httpx.AsyncClient, world: dict[str, Any]) -> None:
    # evaluators can't start or finalize
    assert (
        await api.post(f"{world['base']}/evaluation/start", headers=world["evaluator"])
    ).status_code == 403
    await start(api, world)
    assert (
        await api.post(f"{result_url(world, 'B1')}/finalize", headers=world["evaluator"])
    ).status_code == 403
    # starting twice is refused, and criteria are now locked
    assert (
        await api.post(f"{world['base']}/evaluation/start", headers=world["officer"])
    ).status_code == 409
    criteria = (await api.get(f"{world['base']}/criteria", headers=world["officer"])).json()
    patch = await api.patch(
        f"{world['base']}/criteria/{criteria[0]['id']}",
        json={"title": "Changed later"},
        headers=world["officer"],
    )
    assert patch.status_code == 409
