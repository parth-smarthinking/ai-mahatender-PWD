"""The rules that check one bidder: facts read by the AI, answers given by the officer."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest

from app.criteria.checks import TenderFacts
from app.criteria.rules import BidFacts, DocFacts, Outcome, under_papers_name
from app.criteria.verification import IST, verify
from app.models import Criterion, ResultStatus

LOW = 0.6
CLOSING = datetime(2026, 11, 27, 15, 0, tzinfo=IST)
TENDER = TenderFacts(Decimal("1000000"), date(2026, 11, 27), 3, CLOSING)
DEFINITION = "electrification of buildings"
EMD = Criterion(
    check="earnest_money", params={"required_amount": 38100, "exemption_allowed": "yes"}
)
WORK = Criterion(
    check="verified_experience",
    params={"one_work_percent": 40, "similar_work_definition": DEFINITION},
)


def doc(kind: str, *, read: bool = True, confidence: float = 0.9, **values: Any) -> DocFacts:
    similar = values.pop("similar_work", None)
    fields = {
        name: {"value": value, "page": 1, "confidence": confidence}
        for name, value in values.items()
    }
    return DocFacts(f"id-{kind}", f"{kind}.pdf", kind, fields, read, similar_work=similar)


def receipt(**changes: Any) -> DocFacts:
    values = {
        "payer_name": "Demo Electricals Pvt Ltd",
        "payment_status": "Successful",
        "paid_amount_inr": 38100,
        "paid_at": "2026-11-25T11:45",
        **changes,
    }
    return doc("emd_receipt", **{k: v for k, v in values.items() if v is not None})


def check(criterion: Criterion, *documents: DocFacts) -> Outcome:
    bid = BidFacts("Demo Electricals", None, list(documents))
    if criterion.evidence_doc_types is None:  # the database fills this in, a bare object doesn't
        criterion.evidence_doc_types = []
    return verify(criterion, TENDER, bid, True, LOW)


def asked(outcome: Outcome) -> list[str]:
    return [q["field"] for q in outcome.details.get("questions", [])]


@pytest.mark.parametrize(
    ("changes", "expected", "reason"),
    [
        ({}, ResultStatus.MET, "Rs. 38,100"),
        ({"paid_amount_inr": 30000}, ResultStatus.NOT_MET, "Found Rs. 30,000, required"),
        ({"paid_at": "2026-11-27T15:00"}, ResultStatus.MET, ""),
        ({"paid_at": "2026-11-27T15:01"}, ResultStatus.NOT_MET, "after the deadline"),
        ({"paid_at": "2026-11-28"}, ResultStatus.NOT_MET, "after the deadline"),
        ({"paid_at": "2026-11-26"}, ResultStatus.MET, ""),
        ({"payment_status": "Failed"}, ResultStatus.NOT_MET, "did not succeed"),
        ({"payment_status": "Unsuccessful"}, ResultStatus.NOT_MET, "did not succeed"),
        # The officer's answer wins over the receipt
        ({"payment_status": "Failed", "payment_confirmed": True}, ResultStatus.MET, ""),
        ({"payment_confirmed": False}, ResultStatus.NOT_MET, "did not succeed"),
    ],
)
def test_emd_payment(changes: dict[str, Any], expected: ResultStatus, reason: str) -> None:
    outcome = check(EMD, receipt(**changes))
    assert outcome.status is expected, outcome.reason
    assert reason in outcome.reason


@pytest.mark.parametrize(
    ("changes", "question"),
    [
        ({"payment_status": "Pending"}, "payment_confirmed"),
        ({"payment_status": "Not successful"}, "payment_confirmed"),
        ({"payment_status": None}, "payment_confirmed"),
        ({"payer_name": "Somebody Else"}, "payment_confirmed"),
        ({"payer_name": None}, "payment_confirmed"),
        ({"paid_amount_inr": None}, "paid_amount_inr"),
        ({"paid_at": "2026-11-27"}, "paid_at"),
        ({"paid_at": "last week"}, "paid_at"),
    ],
)
def test_an_unclear_payment_asks_one_question(changes: dict[str, Any], question: str) -> None:
    outcome = check(EMD, receipt(**changes))
    assert outcome.status is ResultStatus.UNCLEAR
    assert asked(outcome) == [question]


def test_a_late_payment_on_the_portal_is_not_a_failure() -> None:
    # The portal takes payments only while a tender is open: the date was extended
    portal = {"tender_reference": "05/2026-27", "emd_paid_inr": 38100}
    late = check(EMD, receipt(paid_at="2026-12-09T13:04", **portal))
    assert late.status is ResultStatus.UNCLEAR
    assert "probably extended" in late.reason
    # Too little stays a failure, whoever printed the receipt
    small = check(EMD, receipt(**{**portal, "emd_paid_inr": 100}))
    assert small.status is ResultStatus.NOT_MET


def test_a_lost_connection_is_not_a_missing_paper() -> None:
    bid = BidFacts("Demo Electricals", None, [])
    licence = Criterion(check="licence_valid", evidence_doc_types=[], params={})
    assert verify(licence, TENDER, bid, True, LOW).status is ResultStatus.NOT_MET
    outcome = verify(licence, TENDER, bid, True, LOW, unanswered=True)
    assert outcome.status is ResultStatus.UNCLEAR
    assert "run it again" in outcome.reason


def test_everything_missing_is_asked_together() -> None:
    outcome = check(EMD, doc("emd_receipt"))
    assert asked(outcome) == ["payment_confirmed", "paid_amount_inr", "paid_at"]


def test_low_confidence_is_never_trusted() -> None:
    certificate = doc("electrical_contractor_licence", confidence=0.3, valid_upto="2030-01-01")
    outcome = check(Criterion(check="licence_valid"), certificate)
    assert outcome.status is ResultStatus.UNCLEAR
    assert asked(outcome) == ["valid_upto"]


def test_registration_class_is_asked_by_its_form_name() -> None:
    certificate = doc("pwd_registration_certificate", category="Electrical")
    outcome = check(
        Criterion(check="pwd_registration", params={"required_class": "A"}), certificate
    )
    assert asked(outcome) == ["registration_class", "valid_upto"]


def test_a_missing_file_fails_but_an_unreadable_one_is_unclear() -> None:
    licence = Criterion(check="licence_valid")
    assert check(licence).status is ResultStatus.NOT_MET
    unreadable = check(licence, doc("electrical_contractor_licence", read=False))
    assert unreadable.status is ResultStatus.UNCLEAR
    assert asked(unreadable) == []


def test_one_valid_certificate_is_enough() -> None:
    old = doc("electrical_contractor_licence", valid_upto="2020-01-01")
    new = doc("electrical_contractor_licence", valid_upto="2028-03-31")
    licence = Criterion(check="licence_valid")
    assert check(licence, old).status is ResultStatus.NOT_MET
    assert check(licence, old, new).status is ResultStatus.MET


@pytest.mark.parametrize(
    ("answer", "expected"),
    [(True, ResultStatus.MET), (False, ResultStatus.NOT_MET), (None, ResultStatus.UNCLEAR)],
)
def test_only_the_officer_settles_an_exemption(answer: bool | None, expected: ResultStatus) -> None:
    values = {} if answer is None else {"exemption_verified": answer}
    outcome = check(EMD, doc("emd_exemption", holder_name="Demo Electricals", **values))
    assert outcome.status is expected


def test_no_fee_is_not_applicable() -> None:
    fee = Criterion(check="tender_fee", params={"required_amount": 0})
    assert check(fee).status is ResultStatus.NOT_APPLICABLE


def work(**changes: Any) -> DocFacts:
    values = {
        "name_of_work": "Electrification of a school",
        "work_reference": "WO-1",
        "completed_value_inr": 500000,
        "completion_date": "2025-06-30",
        **changes,
    }
    return doc("work_completion_certificate", **values)


def judged(similar: bool, confidence: float = 0.9, definition: str = DEFINITION) -> dict[str, Any]:
    return {"similar": similar, "confidence": confidence, "definition": definition}


@pytest.mark.parametrize(
    ("changes", "expected", "questions"),
    [
        ({"similar_work": judged(True)}, ResultStatus.MET, []),
        ({"similar_work": judged(False)}, ResultStatus.NOT_MET, []),
        ({"similar_work": judged(True, 0.3)}, ResultStatus.UNCLEAR, ["qualifying_work"]),
        (
            {"similar_work": judged(True, definition="other")},
            ResultStatus.UNCLEAR,
            ["qualifying_work"],
        ),
        ({}, ResultStatus.UNCLEAR, ["qualifying_work"]),
        ({"similar_work": judged(False), "qualifying_work": True}, ResultStatus.MET, []),
        ({"completion_date": "2027-01-01"}, ResultStatus.NOT_MET, []),
    ],
)
def test_similar_work(
    changes: dict[str, Any], expected: ResultStatus, questions: list[str]
) -> None:
    outcome = check(WORK, work(**changes))
    assert outcome.status is expected, outcome.reason
    assert asked(outcome) == questions


def test_a_custom_requirement_is_left_to_the_officer() -> None:
    assert check(Criterion(check=None)).status is ResultStatus.UNCLEAR


# --- The officer mistyped the bidder's name: one question, not a doubt on every paper ---

FIRM = "RAMDEV PROJECTS PRIVATE LIMITED"
PAN_CARD = doc("pan_details", pan="AAGCR4415F", name=FIRM)
GST = doc("gst_registration_certificate", gstin="27AAGCR4415F1ZI", legal_name=FIRM)
PWD = doc(
    "pwd_registration_certificate",
    **{"category": "Electrical", "class": "A", "valid_upto": "2028-11-29"},
    contractor_name="Ramdev Projects Pvt Ltd",
)


def named(name: str, *documents: DocFacts, **more: Any) -> BidFacts:
    return under_papers_name(BidFacts(name, None, list(documents)), LOW, **more)


def test_a_mistyped_name_is_asked_about_once() -> None:
    bid = named("tfhtsdfs", PAN_CARD, GST, PWD)
    assert (bid.company_name, bid.entered_name) == (FIRM, "tfhtsdfs")

    def run(name: str, kind: str) -> Outcome:
        criterion = Criterion(check=name, params={}, evidence_doc_types=[kind])
        return verify(criterion, TENDER, bid, True, LOW)

    assert run("gst_registration", "gst_registration_certificate").status is ResultStatus.MET
    asked_here = run("pan", "pan_details")
    assert asked_here.status is ResultStatus.UNCLEAR
    assert "entered as 'tfhtsdfs'" in asked_here.reason and FIRM in asked_here.reason
    # An AI answer never settles it: only the officer can say it is the same firm
    ai = {"answer": "met", "reason": "PAN is there", "words": FIRM, "pages": []}
    pan = Criterion(check="pan", params={}, evidence_doc_types=["pan_details"])
    assert verify(pan, TENDER, bid, True, LOW, ai).status is ResultStatus.UNCLEAR


@pytest.mark.parametrize(
    ("entered", "documents"),
    [
        ("Ramdev Projects", [PAN_CARD, GST]),  # the right name
        ("ramdev", [PAN_CARD, GST]),  # a short form: the usual rule knows it
        ("tfhtsdfs", [PAN_CARD]),  # one paper alone proves nothing
        ("tfhtsdfs", [GST]),
        ("tfhtsdfs", [doc("pan_details", pan="ZZZCR4415F", name=FIRM), GST]),  # another PAN
        ("tfhtsdfs", [doc("pan_details", pan="AAGCR4415F", name="Ramesh"), GST]),  # a director
        ("tfhtsdfs", [doc("pan_details", confidence=0.3, pan="AAGCR4415F", name=FIRM), GST]),
        (  # a partner's papers too: whose bid is it?
            "tfhtsdfs",
            [
                PAN_CARD,
                GST,
                doc(
                    "gst_registration_certificate",
                    gstin="27BBBCR4415F1ZI",
                    legal_name="Other Works",
                ),
            ],
        ),
        (  # somebody else's licence
            "tfhtsdfs",
            [PAN_CARD, GST, doc("electrical_contractor_licence", holder_name="Other Works")],
        ),
        (  # the entered firm is real: its licence is here, the PAN and GST are a partner's
            "Alpha Electric",
            [PAN_CARD, GST, doc("work_completion_certificate", contractor_name="Alpha Electric")],
        ),
    ],
)
def test_the_entered_name_stays_when_the_papers_are_not_sure(
    entered: str, documents: list[DocFacts]
) -> None:
    bid = named(entered, *documents)
    assert (bid.company_name, bid.entered_name) == (entered, None)


def test_the_electrical_licence_tells_the_bidder_from_its_civil_partner() -> None:
    partner = "OTHER WORKS PRIVATE LIMITED"
    partners = [
        doc("pan_details", pan="BBBCR4415F", name=partner),
        doc("gst_registration_certificate", gstin="27BBBCR4415F1ZI", legal_name=partner),
        doc("pwd_registration_certificate", contractor_name=partner),
    ]
    licence = doc("electrical_contractor_licence", holder_name="M/s Ramdev Projects Pvt Ltd, Pune")
    assert named("tfhtsdfs", *partners, PAN_CARD, GST).entered_name is None
    bid = named("tfhtsdfs", *partners, PAN_CARD, GST, licence)
    assert (bid.company_name, bid.entered_name) == (FIRM, "tfhtsdfs")
    # The partner's own papers are still another firm's, not the bidder's
    registration = Criterion(
        check="pwd_registration", params={}, evidence_doc_types=["pwd_registration_certificate"]
    )
    assert verify(registration, TENDER, bid, True, LOW).status is not ResultStatus.MET
    # Two firms with a licence: nobody can say whose bid it is
    second = doc("electrical_contractor_licence", holder_name=partner)
    assert named("tfhtsdfs", *partners, PAN_CARD, GST, licence, second).entered_name is None


def test_a_registered_pan_that_differs_keeps_the_entered_name() -> None:
    bid = BidFacts("tfhtsdfs", "ZZZCR4415F", [PAN_CARD, GST])
    assert under_papers_name(bid, LOW) is bid


def test_papers_in_the_former_name_count_under_the_name_on_the_papers() -> None:
    licence = doc("electrical_contractor_licence", holder_name="Ramdev Infotech Pvt Ltd")
    changes = (("Ramdev Infotech Private Limited", FIRM),)
    assert named("tfhtsdfs", PAN_CARD, GST, licence).entered_name is None
    bid = named("tfhtsdfs", PAN_CARD, GST, licence, changes=changes)
    assert bid.entered_name == "tfhtsdfs"
    assert bid.former_names == ("Ramdev Infotech Private Limited",)
