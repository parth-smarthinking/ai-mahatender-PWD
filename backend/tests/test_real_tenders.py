"""What three real tenders and the bids submitted for them taught us (names are changed).

Each test is one mistake that was seen: a cost that was not found, pages that were never read,
a payment that was not recognised, a good bidder shown as failing.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest

from app.ai.llm import FakeLLM, LLMError, LLMResult
from app.ai.match import NotedPage, Requirement, checked, match_requirements
from app.ai.pages import Page
from app.ai.tender_details import fill_missing
from app.ai.tender_facts import TenderFacts as PaperFacts
from app.ai.tender_facts import read_tender_facts
from app.ai.tender_requirements import Source, read_requirements
from app.criteria.checks import TenderFacts
from app.criteria.money import with_rupees, wrong_comparison
from app.criteria.rules import BidFacts, DocFacts, Outcome, other_name, same_firm
from app.criteria.verification import IST, verify
from app.models import Criterion, Document, ResultStatus, Tender
from app.services.amounts import corrected
from app.services.bid_check import former_names, pan_cards
from app.services.checklist_starter import not_asked, starter_criteria
from app.services.paper_values import _Page, find_values

# --- the tender's own details, worded in other ways ---------------------------------------

CITY = (
    "Municipal Corporation Page No: - 1 of 165 Name of Work: Development of Parking near the Bus "
    "Stand Contractor No. of corrections City Engineer CHECK LIST List of all documents. "
    "I.1.3 Estimated Cost Put ToTender - Rs. 7,82,88,775/- I.1.4 E.M.D. - Rs. 3,91,444/- "
    "I.1.6 Time Limit - 360 Calendar Days Including Monsoon."
)
HOSPITAL = (
    "Name of work : : : Construction of 3 rd Floor on Existing Trauma Centre Period of download "
    "of bidding document online As per schedule. TABLE Work No. Name of Work Approximate value "
    "of work (Rs.) Bid Security (Rs.) Cost of Document (Rs.) Period of completion 1 2 3 4 5 6 "
    "1 Construction of 3 rd Floor. Electric Cost 12,63,82,322.00 Civil Cost - 5,00,72,446.00 "
    "Total cost Rs.- 17,64,54,768.00 Rs8,82,500/- In the form of NEFT / RTGS Rs. 4040/- "
    "(Including GST) 12 ( Twelve) Months (Including Monsoon)"
)


def test_a_cost_without_the_usual_words_is_found() -> None:
    city = read_tender_facts([CITY], None).values
    assert (city["estimated_cost"], city["emd"]) == ("78288775", "391444")
    assert city["completion_months"] == 12
    assert city["title"] == "Development of Parking near the Bus Stand"
    hospital = read_tender_facts([HOSPITAL], None).values
    assert hospital["estimated_cost"] == "176454768.00"  # the total, not one of its parts
    assert (hospital["emd"], hospital["completion_months"]) == ("882500", 12)


UNUSUAL = (
    "Zilla Parishad. Work: Repairs to the school roof at Wadi. The whole job is valued at 58.5 "
    "lakh and has to be ready in 180 days. A deposit of Rs. 58,500 goes with the offer. " * 3
)


def details(**values: tuple[str | None, str]) -> FakeLLM:
    answer = {name: {"value": v, "words": w} for name, (v, w) in values.items()}
    return FakeLLM(answers={"tender_details": answer})


async def test_the_ai_finds_what_the_patterns_do_not_and_must_prove_it() -> None:
    facts = PaperFacts()
    llm = details(
        title=("Repairs to the school roof at Wadi", "Work: Repairs to the school roof at Wadi"),
        estimated_cost=("5850000", "The whole job is valued at 58.5 lakh"),
        emd=("58500", "A deposit of Rs. 58,500 goes with the offer"),
        completion_months=("6", "has to be ready in 180 days"),
        reference_no=("ZP/12/2026", "Tender No. ZP/12/2026"),  # not in the papers: invented
    )
    added = await fill_missing(llm, facts, [UNUSUAL])
    assert added == ["title", "estimated_cost", "emd", "completion_months"]
    assert facts.values["estimated_cost"] == "5850000"
    assert facts.values["completion_months"] == 6


async def test_a_figure_that_is_not_in_the_words_is_dropped() -> None:
    llm = details(estimated_cost=("58500000", "The whole job is valued at 58.5 lakh"))
    facts = PaperFacts()
    assert await fill_missing(llm, facts, [UNUSUAL]) == []


async def test_the_ai_is_not_asked_without_need_and_may_fail() -> None:
    llm = details()
    known = dict(title="x", estimated_cost="1", emd="1", completion_months=1)
    assert await fill_missing(llm, PaperFacts(values=known), [UNUSUAL]) == []
    assert llm.calls == []
    assert await fill_missing(FakeLLM(), PaperFacts(), [UNUSUAL]) == []  # no answer: an error
    assert await fill_missing(None, PaperFacts(), [UNUSUAL]) == []


@pytest.mark.parametrize(
    ("words", "allowed"),
    [
        ("Exemption certificate will not be accepted in lieu of Earnest money.", "no"),
        ("Bidders registered with NSIC are exempted from payment of earnest money.", "yes"),
    ],
)
def test_a_refused_exemption_is_not_an_exemption(words: str, allowed: str) -> None:
    page = _Page(Document(id=uuid.uuid4(), original_filename="t.pdf"), 6, words)
    assert find_values([page], Decimal(78288775))["exemption"]["value"] == allowed


# --- nothing is left unread ----------------------------------------------------------------


class Dense:
    """Gives up on more than `most` pages at once, as an answer that is cut off does."""

    def __init__(self, most: int) -> None:
        self.most, self.asked = most, []  # type: ignore[var-annotated]

    async def complete_json(self, **call: Any) -> LLMResult:
        if call["schema_name"] == "group_tender_requirements":
            return LLMResult(
                data={"groups": [], "not_bidder_checks": [], "conflicts": []}, model="m"
            )
        numbers = [
            int(part.text.split()[2]) for part in call["content"] if part.text.startswith("--- P")
        ]
        self.asked.append(numbers)
        if len(numbers) > self.most:
            raise LLMError("answer cut off (max_tokens)")
        return LLMResult(data={"requirements": [], "not_required": []}, model="m")


async def test_pages_full_of_conditions_are_asked_again_in_halves() -> None:
    pages = [Page(n, text=f"condition {n}") for n in range(1, 9)]
    llm = Dense(most=3)
    reading = await read_requirements(llm, [Source("d", "t.pdf", pages)])  # type: ignore[arg-type]
    answered = {n for numbers in llm.asked if len(numbers) <= 3 for n in numbers}
    assert reading.unread == [] and answered == set(range(1, 9))


async def test_only_the_page_that_fails_alone_is_unread() -> None:
    pages = [Page(n, text=f"condition {n}") for n in range(1, 3)]
    llm = Dense(most=0)
    with pytest.raises(LLMError):
        await read_requirements(llm, [Source("d", "t.pdf", pages)])  # type: ignore[arg-type]


def test_a_dash_after_an_amount_is_not_two_zeros() -> None:
    assert corrected(13942717900, "Final cost of work completed Rs 13,94,27,179/-") == 139427179
    assert corrected(5000000, "Rs. 50,00,000/-") is None


# --- the AI's arithmetic is checked --------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "wrong"),
    [
        ("The work of Rs 138613877, which is below the Rs 313.15 lakh minimum.", True),
        ("Capacity Rs 3,52,18,86,289 exceeds the tendered Rs 7,82,88,775.", False),
        ("Rs 45 lakh is below Rs 1.2 crore.", False),
        ("Rs 1,00,000 is above Rs 5,00,000.", True),
        ("Rs 5,00,000, not less than Rs 4,00,000.", False),
        ("Completed 30-07-2025, below page 12.", False),
    ],
)
def test_wrong_comparisons_are_seen(text: str, wrong: bool) -> None:
    assert (wrong_comparison(text) is not None) is wrong


def test_lakh_and_crore_are_also_given_in_rupees() -> None:
    assert with_rupees("i.e.313.15 Lakhs in 2026-27") == "i.e.313.15 Lakhs (31315000) in 2026-27"


PAGE = NotedPage("F1-P1", "d", "b.pdf", 1, "Certificate: work completed at Rs 138613877 in 2025")


def row(answer: str, reason: str, words: str = "work completed at Rs 138613877") -> dict[str, Any]:
    return {"key": "a", "answer": answer, "reason": reason, "pages": ["F1-P1"], "words": words}


def test_a_verdict_from_a_wrong_comparison_is_left_to_the_officer() -> None:
    result = checked(row("not_met", "Rs 138613877 is below Rs 313.15 lakh"), {"F1-P1": PAGE})
    assert result["answer"] == "doubtful" and "Check the figures" in result["reason"]


def test_an_affidavit_before_a_notary_needs_one() -> None:
    asked = Requirement("a", "Affidavit before Executive Magistrate or Notary on stamp paper")
    pages = {"F1-P1": PAGE}
    assert checked(row("met", "It is there"), pages, asked)["answer"] == "doubtful"
    PAGE_2 = NotedPage("F1-P1", "d", "b.pdf", 1, PAGE.notes + ". Red seal: A. B. Notary, NOTARY")
    assert checked(row("met", "It is there"), {"F1-P1": PAGE_2}, asked)["answer"] == "met"


async def test_a_long_answer_is_asked_for_in_smaller_parts() -> None:
    class Short(FakeLLM):
        async def complete_json(self, **call: Any) -> LLMResult:
            keys = [line for line in call["content"][1].text.splitlines() if line.startswith("- ")]
            if len(keys) > 2:
                raise LLMError("answer cut off (max_tokens)")
            rows = [{**row("met", "yes"), "key": k[2:].split(":")[0]} for k in keys]
            return LLMResult(data={"answers": rows}, model="m")

    asked = [Requirement(f"r{n}", "paper") for n in range(6)]
    result = await match_requirements(Short(), "Bidder: X", asked, [PAGE])
    assert result.failed == [] and len(result.answers) == 6


# --- one bidder's papers --------------------------------------------------------------------

CLOSING = datetime(2026, 9, 8, 15, 30, tzinfo=IST)
TENDER = TenderFacts(Decimal(78288775), date(2026, 9, 8), 12, CLOSING)
NAME = "Ramdev Projects Pvt Ltd"


def doc(kind: str, number: int = 1, **values: Any) -> DocFacts:
    fields = {k: {"value": v, "page": 1, "confidence": 0.9} for k, v in values.items()}
    return DocFacts(f"{kind}-{number}", f"{kind}-{number}.pdf", kind, fields, True)


def judge(
    check: str | None,
    *documents: DocFacts,
    title: str = "",
    params: dict[str, Any] | None = None,
    answer: dict[str, Any] | None = None,
    former: tuple[str, ...] = (),
) -> Outcome:
    criterion = Criterion(check=check, title=title, params=params or {}, evidence_doc_types=[])
    bid = BidFacts(NAME, None, list(documents), former)
    return verify(criterion, TENDER, bid, True, 0.6, answer)


def said(answer: str, company: str = "") -> dict[str, Any]:
    place = {"document_id": "d", "filename": "b.pdf", "page": 5}
    return {"answer": answer, "reason": "Why.", "words": "w", "company": company, "pages": [place]}


PORTAL = {
    "payment_status": "Success",
    "paid_amount_inr": 407944,
    "tender_fee_paid_inr": 20500,
    "emd_paid_inr": 391444,
}
BANK = doc("emd_receipt", payer_name=NAME, paid_amount_inr=408121, paid_at="2026-09-06T21:09")
MONEY = {"required_amount": 391444, "exemption_allowed": "no"}


def test_one_portal_page_proves_the_fee_and_the_emd() -> None:
    page = doc("tender_fee_receipt", **PORTAL, payer_name=NAME, paid_at="2026-09-06T21:10")
    fee = judge("tender_fee", page, params={"required_amount": 20000})
    assert fee.status is ResultStatus.MET and "Rs. 20,500" in fee.reason
    emd = judge("earnest_money", page, params=MONEY)
    assert emd.status is ResultStatus.MET and "Rs. 3,91,444" in emd.reason


def test_the_bank_statement_shows_who_paid_and_when() -> None:
    page = doc("tender_fee_receipt", **PORTAL)  # prints neither the payer nor the time
    assert judge("earnest_money", page, params=MONEY).status is ResultStatus.UNCLEAR
    assert judge("earnest_money", page, BANK, params=MONEY).status is ResultStatus.MET
    other = doc(
        "emd_receipt", payer_name="Other Firm", paid_amount_inr=408121, paid_at="2026-09-06"
    )
    assert judge("earnest_money", page, other, params=MONEY).status is ResultStatus.UNCLEAR
    small = doc("emd_receipt", payer_name=NAME, paid_amount_inr=5000, paid_at="2026-09-06")
    assert judge("earnest_money", page, small, params=MONEY).status is ResultStatus.UNCLEAR


def test_a_part_that_is_too_small_fails_although_the_total_is_enough() -> None:
    page = doc(
        "tender_fee_receipt",
        **{**PORTAL, "emd_paid_inr": 100000, "tender_fee_paid_inr": 311944},
        payer_name=NAME,
        paid_at="2026-09-06T21:10",
    )
    assert judge("earnest_money", page, params=MONEY).status is ResultStatus.NOT_MET


def test_another_paper_does_not_hide_the_pan_card() -> None:
    tax = doc("pan_details", 1, name="Ramdev Infotech Pvt Ltd")  # a tax form without a PAN
    card = doc("pan_details", 2, pan="ABCCS1234F", name="RAMDEV PROJECTS PRIVATE LIMITED")
    partner = doc("pan_details", 3, pan="AAACS1234F", name="Shree Civil Pvt Ltd")
    for papers in ([tax, card, partner], [partner, tax, card]):
        outcome = judge("pan", *papers)
        assert outcome.status is ResultStatus.MET and "ABCCS1234F" in outcome.reason


FULL = "RAMDEV PROJECTS PRIVATE LIMITED"
GST = doc("gst_registration_certificate", 1, gstin="27ABCCS1234F1Z5", legal_name=FULL)
CARD = doc("pan_details", 1, pan="ABCCS1234F", name=FULL)
PARTNER_CARD = doc("pan_details", 2, pan="AAACS9876K", name="Shree Civil Pvt Ltd")
PARTNER_GST = doc(
    "gst_registration_certificate", 2, gstin="27AAACS9876K1Z9", legal_name="Shree Civil Pvt Ltd"
)


def test_a_partners_pan_does_not_fail_the_bidders_gst() -> None:
    outcome = judge("gst_registration", GST, PARTNER_CARD, PARTNER_GST)
    assert outcome.status is ResultStatus.UNCLEAR and "Shree Civil" in outcome.reason
    both = judge("gst_registration", PARTNER_CARD, PARTNER_GST, GST, CARD)
    assert both.status is ResultStatus.MET
    only = judge("gst_registration", PARTNER_GST, CARD)
    assert only.status is ResultStatus.UNCLEAR and "own GST" in only.reason
    wrong = doc("pan_details", 3, pan="ZZZCS1234F", name=FULL)  # its own card, another number
    assert judge("gst_registration", GST, wrong).status is ResultStatus.NOT_MET


def test_a_partners_papers_do_not_hide_a_short_name() -> None:
    papers = [GST, CARD, PARTNER_CARD, PARTNER_GST]
    assert same_firm(FULL, BidFacts("Ramdev", None, papers), 0.6)
    assert not same_firm("Shree Civil Pvt Ltd", BidFacts("Ramdev", None, papers), 0.6)
    # Without the bidder's own card the partner's proves nothing
    assert not same_firm(FULL, BidFacts("Ramdev", None, [GST, PARTNER_CARD]), 0.6)
    twin = doc("pan_details", 3, pan="ZZZCS1234F", name="Ramdev Traders Pvt Ltd")
    assert not same_firm(FULL, BidFacts("Ramdev", None, [*papers, twin]), 0.6)


def test_a_pan_card_sorted_as_another_paper_is_still_a_pan_card() -> None:
    notes = (
        "Permanent Account Number (PAN) card issued by Income Tax Department, Govt. of India. "
        f"PAN ABCCS1234F. Name: {FULL}. Date of Incorporation / Formation 07/05/2013."
    )
    file = Document(id=uuid.uuid4(), original_filename="bid.pdf", doc_type="merged_file")

    def cards(text: str, kind: str = "pan_aadhaar_link", readable: bool = True) -> list[DocFacts]:
        file.page_notes = {"pages": [{"page": 96, "notes": text, "readable": readable}]}
        part = Document(
            id=uuid.uuid4(),
            original_filename="bid (p 96).pdf",
            part_of=file.id,
            page_from=96,
            page_to=96,
            doc_type=kind,
        )
        return pan_cards([file], [part])

    [card] = cards(notes)
    assert card.doc_type == "pan_details" and card.filename == "bid (p 96).pdf"
    assert card.fields["pan"]["value"] == "ABCCS1234F" and card.fields["pan"]["page"] == 96
    assert card.fields["name"]["value"] == FULL
    assert judge("pan", card).status is ResultStatus.MET
    assert cards(notes, kind="pan_details") == []  # that page was read as a PAN card already
    assert cards(notes, readable=False) == []
    assert cards(notes + " PAN ZZZCS1234F.") == []  # two numbers: which one is not known
    assert cards("Income tax return of the Income Tax Department. PAN ABCCS1234F. Name: X Y") == []


def test_another_companys_work_is_left_out_if_the_own_works_are_enough() -> None:
    params = {"one_work_percent": 80, "two_works_percent": 50, "similar_work_definition": "wiring"}

    def work(number: int, firm: str, value: int) -> DocFacts:
        paper = doc(
            "work_completion_certificate",
            number,
            name_of_work=f"Wiring {number}",
            work_reference=str(number),
            completed_value_inr=value,
            completion_date="2025-07-30",
            contractor_name=firm,
        )
        paper.similar_work = {"definition": "wiring", "similar": True, "confidence": 0.9}
        return paper

    other = work(2, "Blue Sky Limited", 90000000)
    outcome = judge("verified_experience", work(1, NAME, 80000000), other, params=params)
    assert outcome.status is ResultStatus.MET and "Blue Sky Limited" in outcome.reason
    assert "9,00,00,000" not in outcome.reason
    short = judge("verified_experience", work(1, NAME, 1000000), other, params=params)
    assert short.status is ResultStatus.UNCLEAR  # it passes only with the other company's work


def test_a_former_name_is_the_same_firm() -> None:
    bid = BidFacts(NAME, None, [], ("RAMDEV INFOTECH PRIVATE LIMITED",))
    assert other_name("M/s Ramdev Infotech Pvt Ltd., Mumbai", bid, 0.6) is None
    assert other_name("M/s. Ramdev Projects Pvt Ltd (earlier known as X)", bid, 0.6) is None
    assert other_name("Blue Sky Limited", bid, 0.6) == "Blue Sky Limited"
    without = BidFacts(NAME, None, [])
    assert other_name("M/s Ramdev Infotech Pvt Ltd", without, 0.6) is not None


def test_the_former_name_comes_from_the_registrars_certificate() -> None:
    def file(notes: str) -> Document:
        return Document(page_notes={"pages": [{"page": 1, "notes": notes}]})

    words = (
        "company name changed from RAMDEV INFOTECH PRIVATE LIMITED to RAMDEV PROJECTS PRIVATE "
        "LIMITED with effect from the date of the certificate."
    )
    official = file(f"Certificate issued by the Registrar of Companies. States that the {words}")
    assert former_names([official]) == (
        ("RAMDEV INFOTECH PRIVATE LIMITED", "RAMDEV PROJECTS PRIVATE LIMITED"),
    )
    assert former_names([file(f"A letter of the bidder says the {words}")]) == ()


def test_a_partners_paper_is_in_the_partners_name() -> None:
    consent = judge(
        None, title="Consent letter of the civil contractor", answer=said("met", "Shree")
    )
    assert consent.status is ResultStatus.MET
    own = judge(None, title="Declaration of the contractor", answer=said("met", "Shree Civil"))
    assert own.status is ResultStatus.UNCLEAR


def test_what_only_the_portal_shows_does_not_fail_a_bidder() -> None:
    title = "Bidder must hold a class II or III digital signature certificate"
    outcome = judge(None, title=title, answer=said("not_found"))
    assert outcome.status is ResultStatus.UNCLEAR and "portal" in outcome.reason
    paper = judge(None, title="Solvency certificate", answer=said("not_found"))
    assert paper.status is ResultStatus.NOT_MET


def test_a_requirement_for_partnership_firms_does_not_apply_to_a_company() -> None:
    title = "A partnership firm must submit an authorisation"
    outcome = judge(None, title=title, answer=said("not_applicable"))
    assert outcome.status is ResultStatus.NOT_APPLICABLE


def test_a_work_order_is_not_an_unreadable_certificate() -> None:
    order = doc("work_completion_certificate", 1, name_of_work="Wiring", work_reference="12")
    done = doc(
        "work_completion_certificate",
        2,
        name_of_work="Planetarium",
        work_reference="236/2024",
        completed_value_inr=138613877,
        completion_date="2025-07-30",
        qualifying_work=True,
    )
    params = {"one_work_percent": 80, "similar_work_definition": "buildings"}
    assert judge("verified_experience", order, done, params=params).status is ResultStatus.MET
    unknown = judge("verified_experience", order, params=params)
    assert unknown.status is ResultStatus.UNCLEAR


# --- the checklist asks what the tender asks ------------------------------------------------


def suggestions(*kinds: str) -> dict[str, Any]:
    return {"suggestions": [{"kind": kind, "params": {}} for kind in kinds], "unread": []}


def test_standard_checks_are_only_kept_if_the_tender_asks_for_them() -> None:
    parking = suggestions("tender_fee", "earnest_money", "pan", "other", "other", "other")
    assert not_asked(parking) == {"licence_valid", "pwd_registration"}
    assert not_asked({**parking, "unread": ["t.pdf 8-16"]}) == set()  # it may be on those pages
    assert not_asked(suggestions("pan")) == set()  # too little was found to conclude anything
    assert not_asked(None) == set()
    tender = Tender(title="Development of Parking", work_category="pwd_electrical")
    draft = starter_criteria(tender, {}, None, parking)
    assert [c.code for c in draft] == ["FEE", "EMD", "WORK"]
    work = draft[-1].params["similar_work_definition"]
    assert "Development of Parking" in work and "electrification" not in work


def test_an_electrical_tender_keeps_the_departments_standard() -> None:
    tender = Tender(title="Electrification of the building", work_category="pwd_electrical")
    draft = starter_criteria(tender, {}, None)
    assert [c.code for c in draft] == ["LICENCE", "REG", "FEE", "EMD", "WORK"]
    assert "electrification" in draft[-1].params["similar_work_definition"]
