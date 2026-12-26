"""The checklist's values found in the tender papers by code
(app/modules/checklists/paper_values.py)."""

import uuid
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.criteria.checks import CHECKS, TenderFacts, turnover_minimum, validate_params
from app.infrastructure.storage.s3 import Storage
from app.models import AuditLog, Criterion, Document, Job, Tender
from app.modules.checklists import paper_values
from app.modules.checklists.paper_values import _Page, fill_draft, find_values
from app.modules.tenders.tender_facts import bid_end, completion_days, plausible_emd
from app.workers.runner import SessionFactory
from tests.conftest import AIBox, RecordingQueue
from tests.test_auto_checklist import TWO_FEES
from tests.test_officer_flow import officer_flow
from tests.test_one_reading import CLASS, EMD, FEE, prepare, read_the_papers

COST = Decimal(26206204)
NOTICE = (
    "Pre-Bid Meeting 30/11/2026 @ 12.00 PM. Tender Submission Period 27/11/2026 @11.00 AM TO "
    "04/12/2026 @ 05.30PM. 1 Electrification of the building 26206204/- 150000/- 263000/- "
    "300 Days 2360 .00 (Non- Refundable) and payment of Rs. 1180/- (Including GST) Tender fees"
)
TERMS = (
    "three similar type of work amounting not below to 40% value of the tender cost OR two "
    "similar type of work amounting not below to 50% value of the tender cost OR one similar "
    "type of work amounting not below to 80% value. Turnover: 26206204 /300 = 87354.01 x 365"
)
FORM = "the sum of Rs.81600/- as and by way of earnest money. I claim exemption from earnest money"


def pages(*texts: str) -> list[_Page]:
    document = Document(id=uuid.uuid4(), original_filename="DTP.pdf")
    return [_Page(document, n, text) for n, text in enumerate(texts, start=1)]


def item(check: str, *, standard: bool = False, **params: Any) -> Criterion:
    return Criterion(
        id=uuid.uuid4(), check=check, params=params, needs_verification=standard, source="template"
    )


def filled(criterion: Criterion, guess: float | None = None) -> Criterion:
    fill_draft([criterion], find_values(pages(NOTICE, TERMS, FORM), COST), guess)
    return criterion


def test_the_papers_values_are_found_with_their_pages() -> None:
    found = find_values(pages(NOTICE, TERMS, FORM), COST)
    assert [(c["value"], c["pages"]) for c in found["tender_fee"]] == [(2360, [1]), (1180, [1])]
    amounts = [(c["value"], c["pages"]) for c in found["earnest_money"]]
    assert amounts == [(150000, [1]), (81600, [3])]
    assert found["closing"]["value"] == "2026-12-04T17:30"  # not the pre-bid meeting
    assert found["days"]["value"] == found["yearly"]["days"] == 300
    assert found["works"]["page"] == 2
    assert found["works"]["params"] == {
        "one_work_percent": 80,
        "two_works_percent": 50,
        "three_works_percent": 40,
    }


def test_nothing_is_invented() -> None:
    found = find_values(pages("The bidder shall submit the tender. 25. Earnest money. 26."), COST)
    assert found["tender_fee"] == found["earnest_money"] == []
    assert found["works"] is None and found["yearly"] is None
    assert not {"closing", "days", "exemption"} & found.keys()
    assert not plausible_emd(Decimal(25), COST)  # a clause number
    assert bid_end("Pre-Bid Meeting 30/11/2026 @ 12.00 PM") is None
    assert completion_days("The defects period is 300 days", COST) is None


def test_different_percentages_are_left_to_the_officer() -> None:
    other = "one similar work of 60% of the cost or two similar works of 50%"
    assert find_values(pages(TERMS, other), COST)["works"] is None


def test_of_two_amounts_the_notices_own_is_filled_in() -> None:
    emd = filled(item("earnest_money", required_amount=None))
    assert emd.params["required_amount"] == 150000
    assert emd.nit_evidence and emd.nit_evidence["page"] == 1
    # A form only mentions the exemption: filled in, and the officer is asked
    assert emd.params["exemption_allowed"] == "yes"
    assert emd.needs_verification
    assert emd.nit_evidence["from_template"] == ["exemption_allowed"]


def test_the_programs_own_wrong_guess_is_replaced_but_never_an_officers_value() -> None:
    assert filled(item("earnest_money", required_amount=25.0), 25.0).params["required_amount"] == (
        150000
    )
    typed = filled(item("earnest_money", required_amount=90000, exemption_allowed="no"))
    assert typed.params == {"required_amount": 90000, "exemption_allowed": "no"}
    assert typed.nit_evidence is None


def test_one_amount_where_the_ai_saw_two_is_only_offered() -> None:
    fee = item("tender_fee", required_amount=None)
    found = find_values(pages("Tender fee Rs. 1180/-"), COST)
    fill_draft([fee], found, None, {"tender_fee"})
    assert fee.params["required_amount"] is None
    fill_draft([fee], found, None)
    assert fee.params["required_amount"] == 1180


def test_standard_percentages_are_replaced_and_the_officers_are_not() -> None:
    own = {"one_work_percent": 40, "two_works_percent": 30, "three_works_percent": 20}
    standard = filled(item("verified_experience", standard=True, **own))
    assert standard.params["one_work_percent"] == 80 and not standard.needs_verification
    assert filled(item("verified_experience", **own)).params == own


def test_a_turnover_on_the_yearly_value() -> None:
    turnover = filled(item("maximum_turnover", percent_of_estimated_cost=75, turnover_years=5))
    assert turnover.params["percent_of"] == "yearly_value"
    tender = TenderFacts(COST, None, 10, completion_days=300)
    assert tender.yearly_value == Decimal("31884214.87")
    assert turnover_minimum(turnover.params, tender) == Decimal("23913161.15")
    assert turnover_minimum({"percent_of_estimated_cost": 75}, tender) == Decimal("19654653.00")
    chosen = item("maximum_turnover", percent_of_estimated_cost=75, percent_of="estimated_cost")
    assert filled(chosen).params["percent_of"] == "estimated_cost"
    no_period = TenderFacts(COST, None, None)
    assert turnover_minimum(turnover.params, no_period) is None
    assert CHECKS["maximum_turnover"].thresholds(turnover.params, no_period).warnings
    assert validate_params("maximum_turnover", {**turnover.params, "percent_of": "profit"})


async def test_opening_the_checklist_fills_the_draft_until_it_is_confirmed(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await read_the_papers(flow, ai, queue, CLASS, FEE, EMD)
    job = await db_session.scalar(select(Job).where(Job.kind == "tender.requirements"))
    assert job is not None  # the AI saw two fees, so it leaves the fee empty
    job.result = {**(job.result or {}), "conflicts": [TWO_FEES]}
    await db_session.commit()
    text = "Tender fee Rs. 1180/-. Cost of tender form Rs. 2,360/-. 13454500/- 135000/- 300 Days"
    monkeypatch.setattr(paper_values, "page_texts", lambda *_: {4: text})
    by_code, _ = await prepare(flow, ai)
    fee = by_code["FEE"]
    assert fee["params"]["required_amount"] == 1180
    assert fee["clause"]["page"] == 4 and "1180" in fee["nit_evidence"]["quote"]
    papers = (await flow.ok("GET", f"{flow.tender}/requirements"))["papers"]
    # 12 months were entered on this tender: they count, not the paper's 300 days
    assert papers["days"] is None and papers["yearly_value"] == 13454500
    tender = await db_session.scalar(select(Tender))
    assert tender is not None
    tender.completion_months = None
    await db_session.commit()
    await prepare(flow, ai)
    papers = (await flow.ok("GET", f"{flow.tender}/requirements"))["papers"]
    assert (papers["days"], papers["months"]) == (300, 10)
    assert papers["yearly_value"] == 16369641.67
    assert [amount["value"] for amount in papers["tender_fee"]] == [1180, 2360]
    logs = await db_session.scalars(select(AuditLog).where(AuditLog.action == "criterion.updated"))
    assert "tender papers" in {(log.after or {}).get("filled_by") for log in logs}

    # The officer's own amount stays when the checklist is opened again
    path = f"{flow.tender}/criteria/{fee['id']}"
    assert (await flow.call("PATCH", path, {"params": {"required_amount": 500}})).is_success
    by_code, _ = await prepare(flow, ai)
    assert by_code["FEE"]["params"]["required_amount"] == 500

    # Without "prepare" (the page opened directly, or a confirmed checklist) the screen still
    # gets what the papers say, and no value changes
    details = {k: v for k, v in (tender.details or {}).items() if k != paper_values.KEY}
    tender.details = details
    await db_session.commit()
    papers = (await flow.ok("GET", f"{flow.tender}/requirements"))["papers"]
    assert [amount["value"] for amount in papers["earnest_money"]] == [135000]
    draft = await flow.ok("GET", f"{flow.tender}/criteria")
    assert next(c for c in draft if c["code"] == "FEE")["params"]["required_amount"] == 500

    async def confirmed(*_: object) -> object:
        return object()

    monkeypatch.setattr(paper_values, "active_checklist", confirmed)
    empty = item("tender_fee", required_amount=None)
    await paper_values.fill_from_papers(db_session, test_storage, tender, [empty], None)  # type: ignore[arg-type]
    assert empty.params["required_amount"] is None
