"""A bidder is checked with the officer's own rules (tenders with a checklist).

The same files are given to a bidder's private pre-check and to an officer's evaluation of a
bid: every requirement must get the same answer. No AI: the facts are given as it reads them.
"""

import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document, DocumentStatus, UserRole
from tests.helpers import TENDER_BODY, auth, make_department, make_user

FIRM = {"name": "Suryaprakash Electricals Pvt. Ltd.", "pan": "ZZZCS0001A"}
CLOSING = "2026-12-15T17:00:00+05:30"
SIMILAR = "Internal and external electrification of public buildings"
FEE, EMD = 5900, 134600
Files = dict[str, tuple[str, dict[str, Any]]]  # file name -> (label, facts)


def files() -> Files:
    """Everything the tender asks for, in order."""
    paid = {
        "payer_name": FIRM["name"],
        "payment_status": "Success",
        "tender_reference": "2026_PWD_1",
        "paid_at": "2026-12-10T11:00:00+05:30",
    }
    return {
        "licence.pdf": ("electrical_contractor_licence", {"valid_upto": "2029-03-31"}),
        "pwd.pdf": (
            "pwd_registration_certificate",
            {"category": "Electrical", "class": "A", "valid_upto": "2029-03-31"},
        ),
        "fee.pdf": ("tender_fee_receipt", {**paid, "paid_amount_inr": FEE}),
        "emd.pdf": ("emd_receipt", {**paid, "paid_amount_inr": EMD}),
        "work.pdf": (
            "work_completion_certificate",
            {
                "name_of_work": "Electrification of a college",
                "work_order_number": "WO/12",
                "completed_value_inr": 12_000_000,
                "completion_date": "2025-06-30",
            },
        ),
        "affidavit.pdf": ("non_blacklisting", {}),  # a kind that the AI does not know
    }


def document(name: str, label: str, facts: dict[str, Any], **owner: Any) -> Document:
    known = label != "non_blacklisting"
    extracted: dict[str, Any] = {
        "doc_type": label if known else "other",
        "fields": {k: {"value": v, "page": 1, "confidence": 0.95} for k, v in facts.items()},
        "issues": [] if known else [f"uploaded as '{label}' but looks like 'other'"],
    }
    if label == "work_completion_certificate":
        extracted["similar_work"] = {"definition": SIMILAR, "similar": True, "confidence": 0.9}
    return Document(
        original_filename=name,
        doc_type=label,
        storage_key=f"test/{uuid.uuid4()}",
        content_type="application/pdf",
        size_bytes=1,
        sha256=uuid.uuid4().hex * 2,
        status=DocumentStatus.PROCESSED,
        quality={"readable": True, "pages": 1},
        extracted=extracted,
        **owner,
    )


class Both:
    """One published tender, seen by the officer and by a bidder."""

    def __init__(self, api: httpx.AsyncClient, session: AsyncSession) -> None:
        self.api, self.session = api, session
        self.officer: dict[str, str] = {}
        self.bidder: dict[str, str] = {}
        self.tender = ""

    async def call(self, who: dict[str, str], method: str, path: str, json: Any = None) -> Any:
        response = await self.api.request(method, f"/api/v1{path}", json=json, headers=who)
        assert response.is_success, (path, response.status_code, response.text)
        return response.json() if response.content else None

    async def start(self) -> None:
        pwd = await make_department(self.session, "PWD_SAME")
        await make_user(self.session, "same-officer@pwd.test", UserRole.TENDER_OFFICER, pwd)
        await make_user(self.session, "same-bidder@pwd.test", UserRole.BIDDER)
        self.officer = await auth(self.api, "same-officer@pwd.test")
        self.bidder = await auth(self.api, "same-bidder@pwd.test")
        body = {**TENDER_BODY, "bid_submission_end": CLOSING}
        self.tender = (await self.call(self.officer, "POST", "/tenders", body))["id"]
        await self.call(self.officer, "POST", f"/tenders/{self.tender}/criteria/prepare")
        await self.call(self.officer, "POST", f"/tenders/{self.tender}/publish")
        await self.call(self.bidder, "POST", "/bidder/company", FIRM)

    async def settle(self, **changes: dict[str, Any]) -> None:
        """The officer gives the missing values, adds two papers and confirms."""
        base = f"/tenders/{self.tender}/criteria"
        values: dict[str, dict[str, Any]] = {
            "FEE": {"required_amount": FEE},
            "EMD": {"required_amount": EMD, "exemption_allowed": "yes"},
            "REG": {"required_class": "A"},
            "WORK": {"similar_work_definition": SIMILAR},
        }
        for c in await self.call(self.officer, "GET", base):
            if params := {**values.get(c["code"], {}), **changes.get(c["code"], {})}:
                await self.call(self.officer, "PATCH", f"{base}/{c['id']}", {"params": params})
        for code, kind, mandatory in (
            ("DOC", "non_blacklisting", True),
            ("VISIT", "site_visit_report", False),
        ):
            await self.call(
                self.officer,
                "POST",
                base,
                {
                    "code": code,
                    "title": kind,
                    "check": "required_documents",
                    "evidence_doc_types": [kind],
                    "mandatory": mandatory,
                },
            )
        await self.call(self.officer, "POST", f"{base}/confirm")

    async def precheck(self, given: Files) -> dict[str, Any]:
        made = await self.call(self.bidder, "POST", f"/bidder/tenders/{self.tender}/prechecks")
        tender_id, precheck_id = uuid.UUID(self.tender), uuid.UUID(made["id"])
        for name, (label, facts) in given.items():
            self.session.add(
                document(name, label, facts, tender_id=tender_id, precheck_id=precheck_id)
            )
        await self.session.commit()
        ran = await self.call(self.bidder, "POST", f"/bidder/prechecks/{precheck_id}/run")
        return dict(ran["result"])

    async def evaluation(self, given: Files) -> dict[str, str]:
        bids = f"/tenders/{self.tender}/bids"
        body = {"official_bid_id": "BID-1", "company": FIRM}
        bid = (await self.call(self.officer, "POST", bids, body))["id"]
        for name, (label, facts) in given.items():
            self.session.add(
                document(
                    name, label, facts, tender_id=uuid.UUID(self.tender), bid_id=uuid.UUID(bid)
                )
            )
        await self.session.commit()
        run = {"documents_complete": True}
        ran = await self.call(self.officer, "POST", f"{bids}/{bid}/evaluation/run", run)
        return {r["code"]: r["system_status"] for r in ran["results"]}


@pytest.fixture
async def both(api: httpx.AsyncClient, db_session: AsyncSession) -> Both:
    made = Both(api, db_session)
    await made.start()
    return made


def change(name: str, **facts: Any) -> Callable[[Files], None]:
    def apply(given: Files) -> None:
        given[name] = (given[name][0], {**given[name][1], **facts})

    return apply


def without(*names: str) -> Callable[[Files], None]:
    def apply(given: Files) -> None:
        for name in names:
            del given[name]

    return apply


def exemption(given: Files) -> None:
    del given["emd.pdf"]
    given["udyam.pdf"] = ("emd_exemption", {"holder_name": FIRM["name"]})


def one_page_for_both(given: Files) -> None:
    """The portal shows the fee and the earnest money on one page."""
    del given["emd.pdf"]
    parts = {"paid_amount_inr": FEE + EMD, "tender_fee_paid_inr": FEE, "emd_paid_inr": EMD}
    change("fee.pdf", **parts)(given)


# what is wrong -> (overall, what is not MET, missing files)
CASES: dict[str, tuple[Callable[[Files], None], str, dict[str, str], list[str]]] = {
    "all in order": (lambda given: None, "READY", {}, []),
    "one page for both payments": (one_page_for_both, "READY", {}, []),
    "no fee receipt": (
        without("fee.pdf"),
        "FIX_NEEDED",
        {"FEE": "NOT_MET"},
        ["tender_fee_receipt"],
    ),
    "no earnest money": (without("emd.pdf"), "FIX_NEEDED", {"EMD": "NOT_MET"}, ["emd_receipt"]),
    "an exemption instead": (exemption, "CHECK_NEEDED", {"EMD": "UNCLEAR"}, []),
    "too little earnest money": (
        change("emd.pdf", paid_amount_inr=100),
        "FIX_NEEDED",
        {"EMD": "NOT_MET"},
        [],
    ),
    "somebody else paid": (
        change("fee.pdf", payer_name="Ganesh Power Works"),
        "CHECK_NEEDED",
        {"FEE": "UNCLEAR"},
        [],
    ),
    "paid too late": (
        change("fee.pdf", paid_at="2026-12-20T11:00:00+05:30"),
        "FIX_NEEDED",
        {"FEE": "NOT_MET"},
        [],
    ),
    "too small a work": (
        change("work.pdf", completed_value_inr=10_000),
        "FIX_NEEDED",
        {"WORK": "NOT_MET"},
        [],
    ),
    "no affidavit": (
        without("affidavit.pdf"),
        "FIX_NEEDED",
        {"DOC": "NOT_MET"},
        ["non_blacklisting"],
    ),
    "licence expired": (
        change("licence.pdf", valid_upto="2026-09-30"),
        "FIX_NEEDED",
        {"LICENCE": "NOT_MET"},
        [],
    ),
}


@pytest.mark.parametrize("case", CASES)
async def test_the_bidder_gets_the_officers_answer(both: Both, case: str) -> None:
    alter, overall, not_met, missing = CASES[case]
    await both.settle()
    given = files()
    alter(given)

    result = await both.precheck(given)
    told = {c["code"]: c["status"] for c in result["criteria"]}
    assert told == await both.evaluation(given)
    assert {code: s for code, s in told.items() if s != "MET" and code != "VISIT"} == not_met
    assert told["VISIT"] == "NOT_MET"  # optional: it holds nobody back
    assert result["overall"] == overall
    assert result["missing_documents"] == missing
    flags = {f["code"] for d in result["documents"] for f in d["flags"]}
    assert flags == ({"EXPIRED_BEFORE_BID_END"} if case == "licence expired" else set())
    for c in result["criteria"]:
        assert "No rule for check" not in c["reason"]
        assert "correct it on the checklist" not in c["reason"]  # only the officer can


@pytest.mark.parametrize(
    ("case", "code", "words"),
    [
        ("paid too late", "FEE", "If the closing date was extended, ask the department to"),
        ("an exemption instead", "EMD", "The officer will decide whether the exemption in udyam"),
        ("somebody else paid", "FEE", "Payer 'Ganesh Power Works' differs from the bidder"),
    ],
)
async def test_the_reason_says_what_a_bidder_can_do(
    both: Both, case: str, code: str, words: str
) -> None:
    await both.settle()
    given = files()
    CASES[case][0](given)
    result = await both.precheck(given)
    assert words in next(c["reason"] for c in result["criteria"] if c["code"] == code)


async def test_a_payment_that_is_not_asked_for_is_not_missing(both: Both) -> None:
    await both.settle(FEE={"required_amount": 0})
    given = files()
    del given["fee.pdf"]
    result = await both.precheck(given)
    assert {c["code"]: c["status"] for c in result["criteria"]}["FEE"] == "NOT_APPLICABLE"
    assert (result["overall"], result["missing_documents"]) == ("READY", [])


async def test_a_requirement_the_department_has_not_settled_is_said_so(both: Both) -> None:
    """A published tender whose checklist is still a draft: amounts are missing."""
    shown = await both.call(both.bidder, "GET", f"/bidder/tenders/{both.tender}")
    assert [c["code"] for c in shown["criteria"]] == ["LICENCE", "REG", "FEE", "EMD", "WORK"]
    result = await both.precheck(files())
    fee = next(c for c in result["criteria"] if c["code"] == "FEE")
    assert fee["status"] == "UNCLEAR" and "department" in fee["reason"]
    assert result["overall"] == "CHECK_NEEDED"
    assert result["missing_documents"] == []
