"""Asking a bidder for documents: by email, or with a letter the officer shares by hand."""

import io
import zipfile
from datetime import date, timedelta
from typing import Any
from xml.etree import ElementTree

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.pdf import fonts
from app.infrastructure.storage.s3 import Storage
from app.models import AuditLog, Criterion, CriterionResult, Job, ResultStatus
from app.modules.shortfalls import letter as shortfall_letter
from app.modules.shortfalls.email import LetterItem, ShortfallLetter, plain_text
from app.modules.shortfalls.items import NO_PROOF, NOT_FOUND, NOT_VERIFIED, reason_for_bidder
from app.pipelines.pages import read_pages
from app.workers.runner import SessionFactory
from tests.test_officer_flow import Flow, officer_flow

LETTER = ShortfallLetter(
    bidder="Demo & Sons <Electricals>",
    tender_ref="05/2026-27",
    tender_title="Lighting of the building",
    missing=[
        LetterItem("Income Tax Returns", "AY 2025-26 is missing.", "Not verified", 19),
        LetterItem("Site photos"),
    ],
    reply_by=date(2027, 1, 5),
    office="Electrical Division, Pune",
)
TODAY = date(2026, 12, 24)


def words_of(docx: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(docx)) as package:
        for name in package.namelist():
            ElementTree.fromstring(package.read(name))  # every part is well-formed
        root = ElementTree.fromstring(package.read("word/document.xml"))
    return " ".join(node.text or "" for node in root.iter() if node.tag.endswith("}t"))


def test_both_files_say_the_same() -> None:
    pdf = " ".join(
        (
            read_pages(shortfall_letter.pdf(LETTER, TODAY), "application/pdf", 1)[0].text or ""
        ).split()
    )
    word = " ".join(words_of(shortfall_letter.docx(LETTER, TODAY)).split())
    for text in (pdf, word):
        for said in ("Demo & Sons <Electricals>", "24-12-2026", "05-01-2027", "Not verified"):
            assert said in text
        assert "AY 2025-26 is missing." in text and "Page 19" in text and "Site photos" in text
    assert "Reason: AY 2025-26 is missing." in plain_text(LETTER)


def test_marathi_goes_into_the_word_file(monkeypatch: pytest.MonkeyPatch) -> None:
    letter = ShortfallLetter("राम", "5", "काम", [LetterItem("परवाना")], None, "")
    assert "परवाना" in words_of(shortfall_letter.docx(letter, TODAY))
    monkeypatch.setattr(fonts, "marathi_font", lambda: False)  # a machine without the font
    with pytest.raises(fonts.NotPrintable):
        shortfall_letter.pdf(letter, TODAY)


@pytest.mark.parametrize(
    ("check", "reason", "note", "said"),
    [
        (None, "AY 2025-26 is missing.", None, "AY 2025-26 is missing."),
        (None, "Not found. The AI read 97 pages.", None, "Not found."),
        (None, "The minimums are not stated in the notes.", None, NOT_VERIFIED),
        (
            "bid_capacity",
            "No file found for: x. The AI saw something like it: y.",
            None,
            NOT_VERIFIED,
        ),
        ("earnest_money", "Check that the payment in a.pdf is by this bidder", None, NO_PROOF),
        ("earnest_money", "Check it", "Receipt is not readable", "Receipt is not readable"),
        (
            None,
            "The pact, signed by a Director (F1-P50, F1-P56), has no date on F1-P57. "
            "(the words that prove it could not be found)",
            None,
            "The pact, signed by a Director, has no date on page 57.",
        ),
    ],
)
def test_the_reason_is_written_for_the_bidder(
    check: str | None, reason: str, note: str | None, said: str
) -> None:
    result = CriterionResult(
        system_status=ResultStatus.UNCLEAR, system_reason=reason, officer_note=note
    )
    result.criterion = Criterion(title="x", check=check)
    assert reason_for_bidder(result) == said
    if said == NOT_VERIFIED and check is None:
        result.system_status = ResultStatus.NOT_MET
        assert reason_for_bidder(result) == NOT_FOUND


def test_a_payment_names_the_part_that_is_not_in_order() -> None:
    def said(amount_ok: bool, in_time: bool | None, payment_ok: bool | None = True) -> str:
        result = CriterionResult(
            system_status=ResultStatus.UNCLEAR,
            system_reason="correct it on the checklist",
            details={
                "conditions": [
                    {"key": "payment", "ok": payment_ok},
                    {"key": "amount", "ok": amount_ok, "found": "Rs. 500", "needed": "Rs. 1,180"},
                    {
                        "key": "paid_by",
                        "ok": in_time,
                        "found": "09-12-2026 13:04",
                        "needed": "04-12-2026 17:30",
                    },
                ]
            },
        )
        result.criterion = Criterion(title="Tender fee", check="tender_fee")
        return reason_for_bidder(result)

    late = "The payment was made on 09-12-2026 13:04, after the closing time 04-12-2026 17:30."
    little = "Rs. 500 was paid, but Rs. 1,180 is required."
    extended = (
        "The payment was made on 09-12-2026 13:04, but the closing time in our record is "
        "04-12-2026 17:30. Please send the notice if the closing date was extended."
    )
    assert said(True, None) == extended  # paid on the portal: not called late
    assert said(False, True) == little
    assert said(False, False) == f"{little} {late}"
    assert said(True, None, payment_ok=None) == NO_PROOF


async def checked(flow: Flow) -> None:
    await flow.upload("electrical_contractor_licence")
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    values: dict[str, dict[str, Any]] = {
        "FEE": {"required_amount": 500},
        "EMD": {"required_amount": 38100, "exemption_allowed": "no"},
    }
    await flow.ok("POST", f"{flow.bid}/evaluation/confirm", flow.items(draft, **values))


async def test_a_letter_shared_by_hand(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, evaluator = await officer_flow(api, db_session, session_factory, test_storage)
    await checked(flow)
    path = f"{flow.bid}/shortfall"
    items = await flow.ok("GET", f"{path}/items")
    fee = next(i for i in items if i["name"] == "Tender fee")
    assert fee["reason"] == NO_PROOF and fee["status"] in ("Missing or not met", "Not verified")
    assert all(i["ticked"] for i in items)
    # The system finds it in order now, and only the officer's older answer keeps it open
    row = await db_session.scalar(
        select(CriterionResult).where(CriterionResult.criterion_id == fee["criterion_id"])
    )
    assert row is not None
    before = row.system_status
    row.system_status, row.system_reason = ResultStatus.MET, "Paid Rs. 500"
    row.officer_status, row.system_changed_since_decision = ResultStatus.UNCLEAR, True
    await db_session.commit()
    older = {i["name"]: i for i in await flow.ok("GET", f"{path}/items")}["Tender fee"]
    assert older["ticked"] is False and older["reason"] == NOT_VERIFIED
    row.system_status, row.system_changed_since_decision = before, False
    await db_session.commit()

    # Downloading changes nothing about the bid
    chosen = [{**fee, "reason": "Send the receipt of Rs. 500"}, {"name": "Site photos"}]
    asked = {"missing": chosen, "reply_by": (date.today() + timedelta(days=7)).isoformat()}
    for kind in ("docx", "pdf"):
        file = await flow.call("POST", f"{path}/letter?format={kind}", asked)
        assert file.is_success and f".{kind}" in file.headers["content-disposition"]
    text = " ".join((read_pages(file.content, "application/pdf", 1)[0].text or "").split())
    assert "Send the receipt of Rs. 500" in text and "Demo Electricals" in text
    assert await flow.ok("GET", path) is None
    assert (await flow.call("GET", f"{path}/letter")).status_code == 404
    denied = await flow.call("POST", f"{path}/letter", asked, evaluator)
    assert denied.status_code == 403
    assert (await flow.call("POST", f"{path}/letter", {"missing": []})).status_code == 422

    # Shared by hand: no email job, and the bid waits for the documents as after an email
    saved = await flow.ok("POST", path, asked)
    assert saved["email"] is None and saved["email_status"] == "by_hand"
    kinds = set(await db_session.scalars(select(Job.kind)))
    assert "shortfall.email" not in kinds
    again = await flow.call("GET", f"{path}/letter?format=docx")
    assert "Send the receipt of Rs. 500" in words_of(again.content)
    assert (await flow.call("POST", f"{path}/resend")).status_code == 409
    closed = await flow.ok("POST", f"{path}/verify")
    assert closed["resolved_at"]
    actions = set(await db_session.scalars(select(AuditLog.action)))
    assert {"bid.shortfall_letter", "bid.shortfall_sent", "bid.shortfall_verified"} <= actions


async def test_with_an_email_it_is_sent_as_before(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await checked(flow)
    asked = {"missing": [{"name": "Site photos"}], "email": "bidder@example.com"}
    saved = await flow.ok("POST", f"{flow.bid}/shortfall", asked)
    assert saved["email_status"] == "queued"
    assert "shortfall.email" in set(await db_session.scalars(select(Job.kind)))
