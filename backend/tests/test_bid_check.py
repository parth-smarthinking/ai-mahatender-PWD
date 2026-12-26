"""The AI compares one bidder's whole file with the checklist; code checks its proof."""

import io
import uuid
import zipfile
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.criteria.areas import area_of
from app.criteria.checks import TenderFacts
from app.criteria.rules import BidFacts, DocFacts, evaluate, same_firm
from app.criteria.verification import verify
from app.infrastructure.ai.llm import FakeLLM
from app.infrastructure.storage.s3 import Storage
from app.models import Bid, Criterion, CriterionMethod, Document, JobStatus, ResultStatus
from app.modules.evaluation.match import NotedPage, checked
from app.pipelines.boq import excel_text, read_boq
from app.pipelines.tender_requirements import Found, Reading, _suggest
from app.workers.runner import SessionFactory
from tests.conftest import AIBox, RecordingQueue
from tests.test_document_parts import upload
from tests.test_officer_flow import officer_flow

TENDER = TenderFacts(
    Decimal("1672137"), date(2026, 11, 20), 3, datetime(2026, 11, 20, 12, 30, tzinfo=UTC)
)


def doc(doc_type: str, **values: Any) -> DocFacts:
    fields = {k: {"value": v, "page": 1, "confidence": 0.9} for k, v in values.items()}
    return DocFacts(doc_type, f"{doc_type}.pdf", doc_type, fields, True)


def criterion(check: str | None, title: str = "Something", **params: Any) -> Criterion:
    return Criterion(
        id=uuid.uuid4(),
        code="X",
        title=title,
        check=check,
        method=CriterionMethod.RULE,
        params=params,
        evidence_doc_types=["non_blacklisting"] if check == "required_documents" else [],
        mandatory=True,
    )


def answer(kind: str, reason: str = "because") -> dict[str, Any]:
    place = {"document_id": "d", "filename": "all.pdf", "page": 108}
    pages = [] if kind == "not_found" else [place]
    return {"answer": kind, "reason": reason, "words": "some exact words", "pages": pages}


# --- proof ---------------------------------------------------------------------------------


PAGES = {
    "F1-P1": NotedPage("F1-P1", "d", "all.pdf", 1, "Undertaking: never blacklisted by any office"),
    "F1-P2": NotedPage("F1-P2", "d", "all.pdf", 2, "Faint stamp", readable=False),
}


def row(**values: Any) -> dict[str, Any]:
    base = {"answer": "met", "reason": "r", "pages": ["F1-P1"], "words": "never blacklisted by any"}
    return {**base, **values}


def test_a_pass_needs_words_that_are_really_on_the_page() -> None:
    assert checked(row(), PAGES)["answer"] == "met"
    assert checked(row(words="signed and notarised"), PAGES)["answer"] == "doubtful"
    assert checked(row(words=""), PAGES)["answer"] == "doubtful"
    long = "CA certificate with turnover 2023-24 Rs. 1,05,00,000 and 2024-25 Rs. 11800000 dated"
    figures = {"F1-P1": NotedPage("F1-P1", "d", "all.pdf", 1, long)}
    short = "turnover 2023-24 Rs. 10500000 2024-25 Rs. 11800000"
    assert checked(row(words=short), figures)["answer"] == "met"
    assert checked(row(words=short.replace("118", "998")), figures)["answer"] == "doubtful"
    assert checked(row(pages=["F1-P99"]), PAGES)["answer"] == "doubtful"  # no such page
    assert checked(row(answer="not_met", words="invented words"), PAGES)["answer"] == "doubtful"
    assert checked(row(pages=["F1-P1", "F1-P2"]), PAGES)["answer"] == "doubtful"  # hard to read
    found = checked(row(pages=["f1-p2 ", "F1-P1"], answer="doubtful"), PAGES)
    assert [p["page"] for p in found["pages"]] == [1, 2]  # the page with the words first


# --- the rules with the AI's answer --------------------------------------------------------


def status_of(
    c: Criterion, bid: BidFacts, found: dict[str, Any] | None, all_read: bool = True
) -> ResultStatus:
    return verify(c, TENDER, bid, True, 0.6, found, all_read).status


def test_a_requirement_without_a_rule_gets_the_ai_answer_with_its_page() -> None:
    empty = BidFacts("Firm", None, [])
    c = criterion(None, "Integrity Pact signed by the bidder")
    assert status_of(c, empty, None) is ResultStatus.UNCLEAR
    result = verify(c, TENDER, empty, True, 0.6, answer("met"))
    assert result.status is ResultStatus.MET
    assert result.details["found_by_ai"] is True
    assert result.evidence[0]["page"] == 108 and result.evidence[0]["quote"] == "some exact words"
    # Only a paper that is nowhere fails by itself; a flaw the AI sees in one is for the officer
    flawed = verify(c, TENDER, empty, True, 0.6, answer("not_met", "it expired"))
    assert flawed.status is ResultStatus.UNCLEAR and "it expired" in flawed.reason
    assert status_of(c, empty, answer("doubtful")) is ResultStatus.UNCLEAR
    assert status_of(c, empty, answer("not_found")) is ResultStatus.NOT_MET
    stranger = {**answer("met"), "company": "Other Electricals Pvt Ltd"}
    assert status_of(c, empty, stranger) is ResultStatus.UNCLEAR
    own = {**answer("met"), "company": "M/s Firmly Built Ltd"}
    assert status_of(c, BidFacts("Firmly Built", None, []), own) is ResultStatus.MET
    # Never "not found" while pages are unread, or for something only some bidders need.
    assert status_of(c, empty, answer("not_found"), all_read=False) is ResultStatus.UNCLEAR
    some = criterion(None, "Partnership deed (if applicable)")
    assert status_of(some, empty, answer("not_found")) is ResultStatus.UNCLEAR


@pytest.mark.parametrize(
    "title",
    [
        "Bidder must not be under a declaration of ineligibility issued by the department.",
        "Bidder must disclose in the bid all payments made or intended to agents.",
        "If subcontracting more than 20 percent, the sub-contractor's qualifications.",
        "Information on any litigation or arbitration in the last five years.",
    ],
)
def test_nothing_to_show_is_not_a_failure(title: str) -> None:
    empty = BidFacts("Firm", None, [])
    result = verify(criterion(None, title), TENDER, empty, True, 0.6, answer("not_found"))
    assert result.status is ResultStatus.UNCLEAR
    needed = criterion(None, "Affidavit on Rs. 100 stamp paper")
    assert status_of(needed, empty, answer("not_found")) is ResultStatus.NOT_MET


def test_a_file_that_is_there_but_says_the_wrong_thing_does_not_pass() -> None:
    bid = BidFacts("Firm", None, [doc("non_blacklisting", reviewed_document=True)])
    c = criterion("required_documents", "Undertaking of not being blacklisted")
    assert status_of(c, bid, answer("met")) is ResultStatus.MET
    assert status_of(c, bid, answer("not_met", "for another tender")) is ResultStatus.UNCLEAR
    assert status_of(c, bid, answer("doubtful", "not signed")) is ResultStatus.UNCLEAR
    assert status_of(c, bid, answer("not_found")) is ResultStatus.UNCLEAR
    # labelled wrongly, but the AI found it
    assert status_of(c, BidFacts("Firm", None, []), answer("met")) is ResultStatus.MET


def test_the_ai_never_turns_a_rule_into_a_pass() -> None:
    expired = BidFacts("F", None, [doc("electrical_contractor_licence", valid_upto="2024-01-26")])
    valid = BidFacts("F", None, [doc("electrical_contractor_licence", valid_upto="2028-01-26")])
    c = criterion("licence_valid")
    assert status_of(c, expired, answer("met")) is ResultStatus.NOT_MET
    assert status_of(c, valid, answer("not_found")) is ResultStatus.MET
    assert status_of(c, valid, answer("doubtful")) is ResultStatus.MET
    assert status_of(c, valid, answer("not_met", "other firm")) is ResultStatus.UNCLEAR
    missing = BidFacts("F", None, [])
    assert status_of(c, missing, None) is ResultStatus.NOT_MET
    assert status_of(c, missing, answer("not_found")) is ResultStatus.NOT_MET
    assert status_of(c, missing, answer("met", "on page 108")) is ResultStatus.UNCLEAR


# --- planted faults ------------------------------------------------------------------------


def emd(**values: Any) -> DocFacts:
    base = {
        "payer_name": "Ram Electricals Pvt Ltd",
        "payment_status": "Success",
        "paid_amount_inr": 17000,
        "paid_at": "2026-11-18T10:00",
    }
    return doc("emd_receipt", **{**base, **values})


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({}, ResultStatus.MET),
        ({"tender_reference": "2026_PWDM_832468_1"}, ResultStatus.MET),
        ({"tender_reference": "2022_PWDM_832468_1"}, ResultStatus.UNCLEAR),  # older tender
        ({"paid_at": "2022-11-22"}, ResultStatus.UNCLEAR),  # paid years ago
        ({"payer_name": "Somebody Else Ltd"}, ResultStatus.UNCLEAR),
        ({"paid_amount_inr": 1700}, ResultStatus.NOT_MET),
    ],
)
def test_a_receipt_of_another_tender_is_not_accepted(
    change: dict[str, Any], expected: ResultStatus
) -> None:
    c = criterion("earnest_money", required_amount=17000, exemption_allowed="no")
    bid = BidFacts("Ram Electricals", None, [emd(**change)])
    assert status_of(c, bid, None) is expected


def turnover(**years: float) -> DocFacts:
    values = {k.removeprefix("y").replace("_", "-"): v for k, v in years.items()}
    return doc("turnover_ca_certificate", turnover_by_fy=values)


def test_highest_turnover_of_the_last_five_years() -> None:
    def status(*docs: DocFacts) -> ResultStatus:
        params = {"percent_of_estimated_cost": 80, "turnover_years": 5}
        bid = BidFacts("F", None, list(docs))
        return evaluate("maximum_turnover", params, TENDER, bid, 0.6).status

    assert status(turnover(y2023_24=1_500_000, y2024_25=100)) is ResultStatus.MET
    assert status(turnover(y2023_24=1_000_000, y2024_25=100)) is ResultStatus.NOT_MET
    assert status(turnover(y2015_16=9_000_000)) is ResultStatus.UNCLEAR  # too old to count
    assert status() is ResultStatus.UNCLEAR
    # A figure read ten times too high cannot turn a fail into a pass.
    wrong = turnover(y2023_24=10_000_000)
    assert status(turnover(y2023_24=1_000_000), wrong) is ResultStatus.UNCLEAR
    ended = doc("turnover_ca_certificate", turnover_by_fy={"Year Ended 31st March 2024": 1_500_000})
    assert status(ended) is ResultStatus.MET
    iso = doc("turnover_ca_certificate", turnover_by_fy={"2024-03-31": 1_500_000})
    assert status(iso) is ResultStatus.MET


def test_a_short_name_counts_only_if_pan_and_gst_agree() -> None:
    full = "SAMPLEFIRM PROJECTS PRIVATE LIMITED"
    pan = doc("pan_details", pan="ABCDE1234F", name=full)
    gst = doc("gst_registration_certificate", gstin="27ABCDE1234F1Z5", legal_name=full)
    assert same_firm(full, BidFacts("SampleFirm", None, [pan, gst]), 0.6)
    assert not same_firm(full, BidFacts("SampleFirm", None, [pan]), 0.6)
    other = doc("gst_registration_certificate", gstin="27ABCDE1234F1Z5", legal_name="Other Ltd")
    assert not same_firm(full, BidFacts("SampleFirm", None, [pan, other]), 0.6)
    wrong = doc("gst_registration_certificate", gstin="27ZZZZZ1234F1Z5", legal_name=full)
    assert not same_firm(full, BidFacts("SampleFirm", None, [pan, wrong]), 0.6)
    infotech = "Samplefirm Infotech Pvt Ltd"
    assert not same_firm(infotech, BidFacts("SampleFirm", None, [pan, gst]), 0.6)


def test_a_good_licence_of_another_company_is_not_a_pass() -> None:
    c = criterion("licence_valid")

    def status(holder: str, *more: DocFacts, bidder: str = "SampleFirm") -> ResultStatus:
        licence = doc("electrical_contractor_licence", valid_upto="2028-03-31", holder_name=holder)
        return status_of(c, BidFacts(bidder, None, [licence, *more]), None)

    full = doc("pan_details", pan="ABCDE1234F", name="SAMPLEFIRM PROJECTS PRIVATE LIMITED")
    assert status("M/s Samplefirm Projects Pvt. Ltd., Mumbai", full) is ResultStatus.MET
    assert status("SampleFirm") is ResultStatus.MET
    assert status("Suryaprakash Electricals Pvt. Ltd.", full) is ResultStatus.UNCLEAR
    assert status("Samplefirm Infotech Pvt Ltd", full) is ResultStatus.UNCLEAR  # older name
    assert status("\u0928\u092e\u0941\u0928\u093e", full) is ResultStatus.MET


def test_every_requirement_has_one_of_the_four_areas() -> None:
    assert area_of("licence_valid", [], "") == "legal"
    assert area_of("maximum_turnover", [], "") == "finance"
    assert area_of("required_documents", ["technical_personnel"], "") == "resources"
    assert area_of("required_documents", ["non_blacklisting"], "") == "legal"
    assert area_of(None, [], "Audited balance sheet of five years") == "finance"
    assert area_of(None, [], "List of machinery in possession") == "resources"
    assert area_of(None, [], "Bar chart on letterhead") == "work"
    assert area_of(None, [], "Anything else", {"area": "work"}) == "work"
    assert area_of(None, [], "Anything else", {"area": "nonsense"}) == "legal"


# --- the whole way -------------------------------------------------------------------------


def reading(*notes: str) -> dict[str, Any]:
    return {
        "pages": [
            {
                "page": n,
                "doc_type": "technical_other",
                "first_page": n == 1,
                "title": "t",
                "notes": text,
                "readable": True,
            }
            for n, text in enumerate(notes, 1)
        ]
    }


async def test_one_reading_then_the_checklist_is_compared(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    ai: AIBox,
    queue: RecordingQueue,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    document = await upload(flow, 2)
    await flow.ok("PUT", f"{document}/type", {"doc_type": "technical_other"})
    body = {"title": "Signed Integrity Pact", "code": "PACT"}
    await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    await flow.ok("POST", f"{flow.tender}/criteria", body)
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    values = {
        "FEE": {"required_amount": 0},
        "EMD": {"required_amount": 38100, "exemption_allowed": "no"},
    }

    llm = FakeLLM()
    ai.client = llm
    bid = await flow.ok("POST", f"{flow.bid}/evaluation/confirm", flow.items(draft, **values))
    first = {r["code"]: r for r in bid["results"]}
    assert first["PACT"]["system_status"] == "UNCLEAR"
    view = await flow.ok("GET", f"{flow.bid}/evaluation")
    assert view["ai_check"]["running"] is True
    assert view["ai_check"]["to_read"] == 2
    decide = f"{flow.bid}/evaluation/{first['PACT']['criterion_id']}"
    assert (await flow.call("PUT", decide, {"status": "UNCLEAR"})).status_code == 409  # wait

    job_id = str(queue.job_ids[-1])
    key = first["PACT"]["criterion_id"]
    llm.answers = {
        "find_document_pages": reading("Integrity Pact signed by Ram, stamp visible", "blank"),
        "match_requirements": {
            "answers": [
                {
                    "key": key,
                    "answer": "met",
                    "reason": "Signed by Ram",
                    "pages": ["F1-P1", "F2-P1"],
                    # words really on the page: a typed page's notes are its own text, and
                    # proof is checked against them
                    "words": "e-TENDER NOTICE No. PWDE/NSK/2026-27/001",
                }
            ]
        },
    }
    assert await flow.run(job_id, llm) is JobStatus.SUCCEEDED
    view = await flow.ok("GET", f"{flow.bid}/evaluation")
    result = {r["code"]: r for r in view["results"]}["PACT"]
    assert result["system_status"] == "MET" and result["details"]["found_by_ai"] is True
    assert result["evidence"][0]["page"] == 1
    assert view["ai_check"]["status"] == "done" and view["ai_check"]["pages"] == 2

    # The same files and checklist are never read or compared twice.
    calls, jobs = len(llm.calls), len(queue.job_ids)
    await flow.ok("POST", f"{flow.bid}/evaluation/run", {"documents_complete": True})
    assert (len(llm.calls), len(queue.job_ids)) == (calls, jobs)
    view = await flow.ok("GET", f"{flow.bid}/evaluation")
    assert {r["code"]: r for r in view["results"]}["PACT"]["system_status"] == "MET"

    # One click accepts the passes, but never a fail.
    await flow.ok("POST", f"{flow.bid}/evaluation/accept-all", {})
    view = await flow.ok("GET", f"{flow.bid}/evaluation")
    decided = {r["code"]: r["officer_status"] for r in view["results"]}
    assert decided["PACT"] == "MET"
    assert decided["LICENCE"] is None

    # A new file: the old comparison no longer counts, and only the new file is read.
    second = await upload(flow, 1)
    await flow.ok("PUT", f"{second}/type", {"doc_type": "technical_other"})
    run = await flow.ok("POST", f"{flow.bid}/evaluation/run", {"documents_complete": True})
    kept = {r["code"]: r for r in run["results"]}["PACT"]
    assert kept["officer_status"] == "MET" and not kept["system_changed_since_decision"]
    view = await flow.ok("GET", f"{flow.bid}/evaluation")
    assert view["ai_check"]["to_read"] == 1
    llm.calls.clear()
    llm.answers["find_document_pages"] = reading("Another page")
    assert await flow.run(str(queue.job_ids[-1]), llm) is JobStatus.SUCCEEDED
    names = [c["schema_name"] for c in llm.calls]
    assert names.count("find_document_pages") == 1
    view = await flow.ok("GET", f"{flow.bid}/evaluation")
    kept = {r["code"]: r for r in view["results"]}["PACT"]
    assert kept["system_status"] == "MET" and not kept["system_changed_since_decision"]


async def test_a_failed_comparison_leaves_the_rules_answers(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    ai: AIBox,
    queue: RecordingQueue,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    document = await upload(flow, 1)
    await flow.ok("PUT", f"{document}/type", {"doc_type": "technical_other"})
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    values = {
        "FEE": {"required_amount": 0},
        "EMD": {"required_amount": 38100, "exemption_allowed": "no"},
    }
    ai.client = FakeLLM()
    await flow.ok("POST", f"{flow.bid}/evaluation/confirm", flow.items(draft, **values))
    assert await flow.run(str(queue.job_ids[-1]), ai.client) is JobStatus.FAILED
    view = await flow.ok("GET", f"{flow.bid}/evaluation")
    assert view["ai_check"]["status"] == "failed" and view["ai_check"]["running"] is False
    assert len(view["results"]) == 5
    row = await db_session.get(Bid, uuid.UUID(view["bid_id"]))
    assert row is not None and await db_session.get(Document, uuid.UUID(document.rsplit("/", 1)[1]))
    # It can be started again.
    before = len(queue.job_ids)
    await flow.ok("POST", f"{flow.bid}/evaluation/run", {"documents_complete": True})
    assert len(queue.job_ids) == before + 1


# --- tender papers -------------------------------------------------------------------------


def wanted(page: int, **values: Any) -> Found:
    base: dict[str, Any] = {
        "kind": "other",
        "title": f"Paper on page {page}",
        "document_id": "dtp",
        "filename": "dtp.pdf",
        "page": page,
        "quote": f"quote {page}",
        "quote_checked": True,
        "params": {},
        "document_type": None,
        "conditional": False,
    }
    return Found(**{**base, **values})


def suggested(*found: Found) -> Reading:
    reading = Reading()
    _suggest(list(found), [[i] for i in range(len(found))], set(), reading)
    return reading


def test_general_conditions_are_kept_apart_from_the_list() -> None:
    items = [wanted(11, title=f"Paper {n}") for n in range(6)]
    reading = suggested(wanted(3), *items, wanted(12), wanted(27), wanted(40, corrigendum=1))
    assert {s["page"]: s["listed"] for s in reading.suggestions} == {
        3: True,
        11: True,
        12: True,
        27: False,
        40: True,
    }
    few = suggested(wanted(3), wanted(27))  # no clear list: nothing is called general
    assert all(s["listed"] for s in few.suggestions)


def test_a_later_corrigendum_replaces_the_older_value() -> None:
    reading = Reading()
    old = wanted(11, kind="earnest_money", params={"required_amount": 17000})
    new = wanted(
        1,
        kind="earnest_money",
        params={"required_amount": 20000},
        filename="c.pdf",
        document_id="c",
        corrigendum=1,
    )
    _suggest([old, new], [[0, 1]], set(), reading)
    assert reading.suggestions[0]["params"] == {"required_amount": 20000}
    assert reading.suggestions[0]["document_id"] == "c"
    assert "the changed value is used" in reading.conflicts[0]


async def test_one_page_is_shown_as_a_picture(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    document = (await upload(flow, 3)).rsplit("/", 1)[1]
    pages = f"/api/v1/documents/{document}/pages"
    shown = await flow.call("GET", f"{pages}/3")
    assert shown.status_code == 200 and shown.content.startswith(b"\xff\xd8")
    assert (await flow.call("GET", f"{pages}/4")).status_code == 404
    assert (await flow.call("GET", f"{pages}/0")).status_code == 404
    assert (await api.get(f"{pages}/1")).status_code == 401


# --- BOQ -----------------------------------------------------------------------------------


def xlsx(*rows: list[str | float]) -> bytes:
    lines = []
    for cells in rows:
        inner = "".join(
            f"<c><v>{c}</v></c>"
            if isinstance(c, float)
            else f'<c t="inlineStr"><is><t>{c}</t></is></c>'
            for c in cells
        )
        lines.append(f"<row>{inner}</row>")
    sheet = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        + "".join(lines)
        + "</sheetData></worksheet>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as book:
        book.writestr("xl/worksheets/sheet1.xml", sheet)
    return out.getvalue()


async def test_the_blank_boq_is_read_and_its_total_must_be_printed() -> None:
    text = excel_text(xlsx(["Point wiring", 120.0], ["Total", 1672137.0]))
    assert text.splitlines() == ["Point wiring | 120.0", "Total | 1672137.0"]
    llm = FakeLLM({"read_boq": {"work": "Wiring", "total": 1672137}})
    assert (await read_boq(llm, text))[0] == {"work": "Wiring", "total": 1672137}
    llm = FakeLLM({"read_boq": {"work": "Wiring", "total": 999}})
    assert (await read_boq(llm, text))[0]["total"] is None


def test_a_dangerous_excel_file_is_refused() -> None:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as book:
        book.writestr("xl/worksheets/sheet1.xml", "<!DOCTYPE a [<!ENTITY b 'c'>]><a/>")
    with pytest.raises(ValueError):
        excel_text(out.getvalue())
