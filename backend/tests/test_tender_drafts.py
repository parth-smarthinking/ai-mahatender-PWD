"""Create tender with AI: values -> DTP + notice + BOQ from the South Mumbai B-1 template.

The AI is always the FakeLLM here; the documents are made from the real approved blanks.
"""

import io
from datetime import datetime
from decimal import Decimal
from typing import Any

import httpx
import olefile
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.ai.llm import FakeLLM
from app.models import UserRole
from app.modules.drafting.documents.generate import PREVIEW_WATERMARK, generate
from app.modules.drafting.documents.pdf_fill import pdf_text
from app.modules.drafting.documents.template import load_tender_template
from app.modules.drafting.documents.values import IST, check_values, in_words, indian
from app.modules.drafting.documents.xls_fill import XlsFillError, fill_xls, has_macros, read_cells
from app.modules.drafting.intake import amount_from_words, read_tender_details
from tests.conftest import AIBox
from tests.helpers import auth, make_department, make_user

KEY = "south_mumbai_b1_v1"
TEMPLATE = load_tender_template(KEY)
assert TEMPLATE is not None

VALUES: dict[str, str] = {
    "notice_no": "31",
    "financial_year": "2026-27",
    "estimate_no": "OW/C/HA/4512/2026-27",
    "name_of_work": "Supplying, installing, testing and commissioning of LED light fittings at "
    "Court Room No. 12, City Civil Court, Fort, Mumbai 32",
    "estimated_cost": "1324956",
    "emd": "13250",
    "security_deposit": "27000",
    "sd_initial": "13250",
    "sd_from_bills": "13750",
    "completion_period": "6 Months",
    "class_of_contractor": "Valid Electrical License and registered electrical contractor in "
    "the appropriate class, with experience of similar work in Govt. buildings.",
    "bid_start": "2026-12-02T13:00",
    "bid_end": "2026-12-10T13:00",
    "prebid": "Not Applicable",
    "opening_at": "2026-12-11T14:00",
    "opening_place": (
        "office of the Executive Engineer, South Mumbai Elect. Division, P.W.D, Mumbai."
    ),
    "tender_fee": "500/- + GST (Non Refundable)",
    "boq_unit": "Nos",
}

# "Now" for checking VALUES: before the bidding opens. The dates above are fixed (the generated
# documents are checked for them), so the real clock would make the bid end "in the past"
# and these tests would fail from 10 Dec 2026 on.
BEFORE_THE_BIDS = datetime(2026, 12, 1, 10, 0, tzinfo=IST)

OFFICER_TEXT = (
    "Notice no 31 of 2026-27, estimate number OW/C/HA/4512/2026-27. Work: Supplying, installing, "
    "testing and commissioning of LED light fittings at Court Room No. 12, City Civil Court, "
    "Fort, Mumbai 32. Estimated cost Rs. 13,24,956. EMD 13,250. Time limit 6 Months."
)


def intake_answer(**found: tuple[str, str, float]) -> dict[str, Any]:
    """FakeLLM's answer: found = {field: (value, quote, confidence)}; the rest null."""
    fields = {f.name: {"value": None, "quote": None, "confidence": 0.0} for f in TEMPLATE.fields}
    for name, (value, quote, confidence) in found.items():
        fields[name] = {"value": value, "quote": quote, "confidence": confidence}
    return {"fields": fields, "unclear": []}


GOOD_READING = intake_answer(
    notice_no=("31", "Notice no 31", 0.95),
    financial_year=("2026-27", "31 of 2026-27", 0.9),
    estimate_no=("OW/C/HA/4512/2026-27", "OW/C/HA/4512/2026-27", 0.95),
    name_of_work=(VALUES["name_of_work"], VALUES["name_of_work"], 0.9),
    estimated_cost=("1324956", "Rs. 13,24,956", 0.95),
    emd=("13250", "EMD 13,250", 0.95),
    completion_period=("6 Months", "Time limit 6 Months", 0.9),
)


# --- formatting and rules -------------------------------------------------------------------


def test_indian_numbers_and_words() -> None:
    assert indian(Decimal("3500604")) == "35,00,604"
    assert indian(Decimal("13250")) == "13,250"
    assert indian(Decimal("999")) == "999"
    assert indian(Decimal("123456789.5")) == "12,34,56,789.50"
    assert in_words(Decimal("35100")) == "Thirty Five Thousand One Hundred Only"
    assert in_words(Decimal("13450000")) == "One Crore Thirty Four Lakh Fifty Thousand Only"
    assert in_words(Decimal("10.25")) == "Ten and Twenty Five Paise Only"


def test_amount_in_officer_words() -> None:
    assert amount_from_words("Rs. 35,00,604/-") == 3500604
    assert amount_from_words("35 lakh") == 3500000
    assert amount_from_words("1.25 crore") == 12500000
    assert amount_from_words("between 10 and 12 lakh") is None  # two numbers: not clear


def test_values_are_checked_never_filled() -> None:
    errors, warnings = check_values(TEMPLATE, VALUES, BEFORE_THE_BIDS)
    assert errors == {} and warnings == []

    errors, _ = check_values(
        TEMPLATE, {k: v for k, v in VALUES.items() if k != "emd"}, BEFORE_THE_BIDS
    )
    assert errors == {"emd": "Missing"}  # missing is reported, not computed as 1%

    bad = {**VALUES, "emd": "2000000", "bid_end": "2026-12-01T10:00", "notice_no": "No. 31"}
    errors, _ = check_values(TEMPLATE, bad, BEFORE_THE_BIDS)
    assert errors["emd"].startswith("Must be less than the estimated cost (Rs. ")
    assert errors["bid_end"] == "Must be after the bid submission start"
    assert errors["notice_no"].startswith("Not in the expected form")

    errors, _ = check_values(
        TEMPLATE, {**VALUES, "name_of_work": "नवीन इमारतीचे विद्युतीकरण"}, BEFORE_THE_BIDS
    )
    assert "English" in errors["name_of_work"]

    long_title = {**VALUES, "estimate_no": "E" * 60, "name_of_work": "x" * 259}
    errors, _ = check_values(
        TEMPLATE, long_title, BEFORE_THE_BIDS
    )  # each fits; together too long for the BOQ
    assert "BOQ has room" in errors["name_of_work"]

    _, warnings = check_values(TEMPLATE, {**VALUES, "emd": "50000"}, BEFORE_THE_BIDS)
    assert warnings == []  # no "usual percentage" advice: the officer decides the amounts


# --- AI reading -----------------------------------------------------------------------------


async def test_ai_values_must_be_quoted_and_match() -> None:
    answer = intake_answer(
        estimated_cost=("1324956", "Rs. 13,24,956", 0.95),  # fine
        emd=("13500", "EMD 13,250", 0.95),  # amount doesn't match its own quote
        security_deposit=("26500", "2% security deposit", 0.9),  # computed, not said
        notice_no=("31", "notice number thirty one", 0.9),  # quote not in the text
        completion_period=("6 Months", "Time limit 6 Months", 0.3),  # unsure
    )
    llm = FakeLLM(answers={"tender_intake": answer})
    intake = await read_tender_details(llm, TEMPLATE, OFFICER_TEXT)
    assert set(intake.readings) == {"estimated_cost"}
    assert intake.readings["estimated_cost"].value == "1324956"
    unclear = {u["field"] for u in intake.unclear}
    assert {"emd", "security_deposit", "notice_no", "completion_period"} <= unclear
    assert OFFICER_TEXT in llm.calls[0]["content"][0].text

    # --- generating -----------------------------------------------------------------------------

    # the real warning: once the bid end has passed, the officer is told
    late = datetime(2026, 12, 10, 14, 0, tzinfo=IST)
    _, warnings = check_values(TEMPLATE, VALUES, late)
    assert warnings == [{"field": "bid_end", "message": "The bid submission end is in the past."}]


def test_generate_fills_all_three_consistently() -> None:
    made = generate(TEMPLATE, VALUES)
    assert made.ok, [c for c in made.checks if not c["ok"]]
    dtp = " ".join(pdf_text(made.files["dtp"]))
    notice = " ".join(pdf_text(made.files["notice"]))
    for text in (dtp, notice):
        assert "13,24,956/-" in text and "13,250/-" in text and "27,000/-" in text
        assert "31 of 2026-27" in text
        assert "02.12.2026 @" in text and "13:00 hrs" in text
    assert "35,100" not in dtp and "71,000" not in dtp  # the old tender's figures are gone
    assert "Thirteen Thousand Two Hundred Fifty Only" in dtp
    assert "Rs.13,750/-" in dtp  # clause 1.6 A (iii)

    boq = made.files["boq"]
    assert len(boq) == len(TEMPLATE.blank("boq")) and has_macros(boq)
    cells = read_cells(boq, [(1, 0), (4, 0), (5, 0), (12, 1), (12, 3), (12, 4), (12, 5)])
    assert cells[(1, 0)] == "BoQ_Ver4.0"
    assert (
        cells[(4, 0)].rstrip()
        == cells[(12, 1)].rstrip()
        == (f"Est. No. {VALUES['estimate_no']} : {VALUES['name_of_work']}")
    )
    assert cells[(5, 0)].rstrip() == "Tender Notice No. 31 of 2026-27"
    assert (cells[(12, 3)], cells[(12, 4)], cells[(12, 5)]) == (1.0, "Nos", 1324956.0)


def test_boq_changes_only_the_placeholders() -> None:
    blank = TEMPLATE.blank("boq")
    filled, _ = fill_xls(blank, TEMPLATE.documents["boq"].cells, {
        "work_title": "Short title", "notice_no": "1", "financial_year": "2026-27",
        "boq_item_code": "", "boq_unit": "Nos", "estimated_cost_number": "100",
    })  # fmt: skip
    with olefile.OleFileIO(io.BytesIO(blank)) as a, olefile.OleFileIO(io.BytesIO(filled)) as b:
        for stream in a.listdir():
            path = "/".join(stream)
            if path != "Workbook":
                assert a.openstream(path).read() == b.openstream(path).read(), path
        before, after = a.openstream("Workbook").read(), b.openstream("Workbook").read()
    assert (
        len(before) == len(after) and sum(x != y for x, y in zip(before, after, strict=True)) < 120
    )


def test_boq_refuses_text_longer_than_its_space() -> None:
    with pytest.raises(XlsFillError) as error:
        fill_xls(TEMPLATE.blank("boq"), TEMPLATE.documents["boq"].cells, {
            "work_title": "x" * 400, "notice_no": "1", "financial_year": "2026-27",
            "boq_item_code": "", "boq_unit": "Nos", "estimated_cost_number": "100",
        })  # fmt: skip
    assert error.value.field == "work_title"


def test_preview_is_watermarked() -> None:
    made = generate(TEMPLATE, VALUES, PREVIEW_WATERMARK)
    assert all(PREVIEW_WATERMARK in page for page in pdf_text(made.files["notice"]))
    assert PREVIEW_WATERMARK not in " ".join(pdf_text(generate(TEMPLATE, VALUES).files["notice"]))


# --- the officer's flow through the API -----------------------------------------------------


@pytest.fixture
async def officer(api: httpx.AsyncClient, db_session: AsyncSession) -> dict[str, str]:
    pwd = await make_department(db_session, "PWD_ELECTRICAL")
    await make_user(db_session, "officer@pwd.test", UserRole.TENDER_OFFICER, pwd)
    return await auth(api, "officer@pwd.test")


async def test_full_flow_text_to_approved_documents(
    api: httpx.AsyncClient, officer: dict[str, str], ai: AIBox
) -> None:
    ai.client = FakeLLM(answers={"tender_intake": GOOD_READING})
    created = await api.post(
        "/api/v1/tender-drafts", json={"template_key": KEY, "text": OFFICER_TEXT}, headers=officer
    )
    assert created.status_code == 201, created.text
    draft = created.json()
    base = f"/api/v1/tender-drafts/{draft['id']}"
    assert draft["fields"]["estimated_cost"] == {
        "value": "1324956", "source": "ai", "quote": "Rs. 13,24,956", "confidence": 0.95
    }  # fmt: skip
    assert draft["fields"]["opening_place"]["source"] == "template"
    asked = {q["field"] for q in draft["questions"]}
    assert {"security_deposit", "bid_start", "bid_end", "class_of_contractor"} <= asked
    assert not draft["ready_to_generate"]
    blocked = await api.post(f"{base}/generate", headers=officer)
    assert blocked.status_code == 422

    rest = {k: v for k, v in VALUES.items() if draft["fields"].get(k, {}).get("value") != v}
    filled = await api.patch(
        f"{base}/fields", json={"values": rest, "revision": draft["revision"]}, headers=officer
    )
    assert filled.status_code == 200, filled.text
    draft = filled.json()
    assert draft["ready_to_generate"] and draft["questions"] == []
    assert draft["fields"]["security_deposit"]["source"] == "officer"

    version = (await api.post(f"{base}/generate", headers=officer)).json()
    assert version["number"] == 1 and all(c["ok"] for c in version["checks"])
    assert version["previews"] == ["dtp", "notice"]
    emd_places = [i for i in version["inserted"]["dtp"] if i["field"] == "emd"]
    assert {i["page"] for i in emd_places} == {2, 4, 17, 28}
    assert emd_places[0]["label"] == "Earnest money deposit (Rs.)"

    preview = await api.get(f"{base}/versions/1/preview/notice", headers=officer)
    assert preview.status_code == 200
    assert PREVIEW_WATERMARK in " ".join(pdf_text(preview.content))
    early = await api.get(f"{base}/versions/1/download/boq", headers=officer)
    assert early.status_code == 409  # approval comes first

    # a correction after generating: the old documents can no longer be approved
    draft = (await api.get(base, headers=officer)).json()
    fixed = await api.patch(
        f"{base}/fields",
        json={"values": {"emd": "13300", "sd_initial": "13300"}, "revision": draft["revision"]},
        headers=officer,
    )
    assert fixed.json()["status"] == "editing"
    stale = await api.post(f"{base}/versions/1/approve", json={"confirm": True}, headers=officer)
    assert stale.status_code == 409

    assert (await api.post(f"{base}/generate", headers=officer)).json()["number"] == 2
    approved = await api.post(f"{base}/versions/2/approve", json={"confirm": True}, headers=officer)
    assert approved.status_code == 200, approved.text
    assert approved.json()["downloads"] == ["boq", "dtp", "notice"]

    final = await api.get(f"{base}/versions/2/download/notice", headers=officer)
    text = " ".join(pdf_text(final.content))
    assert "13,300/-" in text and PREVIEW_WATERMARK not in text
    boq = await api.get(f"{base}/versions/2/download/boq", headers=officer)
    assert boq.headers["content-type"] == "application/vnd.ms-excel" and has_macros(boq.content)

    draft = (await api.get(base, headers=officer)).json()
    assert draft["status"] == "approved" and draft["approved_version"] == 2
    assert [v["number"] for v in draft["versions"]] == [1, 2]  # version 1 is kept
    actions = [h["action"] for h in (await api.get(f"{base}/history", headers=officer)).json()]
    # Sorted: a test is one transaction, so all rows have the same time and no fixed order.
    assert sorted(actions) == sorted([
        "tender_draft.created", "tender_draft.ai_read", "tender_draft.fields_changed",
        "tender_draft.generated", "tender_draft.fields_changed", "tender_draft.generated",
        "tender_draft.approved", "tender_draft.downloaded", "tender_draft.downloaded",
    ])  # fmt: skip


async def test_ai_never_overwrites_the_officer(
    api: httpx.AsyncClient, officer: dict[str, str], ai: AIBox
) -> None:
    draft = (await api.post("/api/v1/tender-drafts", json={"template_key": KEY},
                            headers=officer)).json()  # fmt: skip
    base = f"/api/v1/tender-drafts/{draft['id']}"
    await api.patch(
        f"{base}/fields", json={"values": VALUES, "revision": draft["revision"]}, headers=officer
    )
    ai.client = FakeLLM(answers={"tender_intake": intake_answer(
        emd=("14000", "EMD 14,000", 0.95))})  # fmt: skip
    read = await api.post(f"{base}/read", json={"text": "EMD 14,000 please"}, headers=officer)
    draft = read.json()
    assert draft["fields"]["emd"] == {"value": "13250", "source": "officer"}
    assert draft["conflicts"][0]["text_says"] == "14000"
    assert draft["questions"][0]["kind"] == "conflict" and not draft["ready_to_generate"]
    assert (await api.post(f"{base}/generate", headers=officer)).status_code == 422

    settled = await api.patch(
        f"{base}/fields", json={"values": {"emd": "13250"}, "revision": draft["revision"]},
        headers=officer,
    )  # fmt: skip
    assert settled.json()["conflicts"] == [] and settled.json()["ready_to_generate"]


async def test_edits_need_the_latest_revision(
    api: httpx.AsyncClient, officer: dict[str, str]
) -> None:
    draft = (await api.post("/api/v1/tender-drafts", json={"template_key": KEY},
                            headers=officer)).json()  # fmt: skip
    base = f"/api/v1/tender-drafts/{draft['id']}"
    ok = await api.patch(f"{base}/fields", json={"values": {"notice_no": "5"}, "revision": 1},
                         headers=officer)  # fmt: skip
    assert ok.status_code == 200
    late = await api.patch(f"{base}/fields", json={"values": {"notice_no": "6"}, "revision": 1},
                           headers=officer)  # fmt: skip
    assert late.status_code == 409


async def test_other_departments_cannot_see_a_draft(
    api: httpx.AsyncClient, db_session: AsyncSession, officer: dict[str, str]
) -> None:
    draft = (await api.post("/api/v1/tender-drafts", json={"template_key": KEY},
                            headers=officer)).json()  # fmt: skip
    other = await make_department(db_session, "PWD_CIVIL")
    await make_user(db_session, "civil@pwd.test", UserRole.TENDER_OFFICER, other)
    stranger = await auth(api, "civil@pwd.test")
    assert (
        await api.get(f"/api/v1/tender-drafts/{draft['id']}", headers=stranger)
    ).status_code == 404
    assert (await api.get("/api/v1/tender-drafts", headers=stranger)).json() == []


async def test_speech_and_ai_switched_off(
    api: httpx.AsyncClient, officer: dict[str, str], ai: AIBox
) -> None:
    files = {"audio": ("note.webm", b"\x1a\x45\xdf\xa3 fake audio", "audio/webm")}
    off = await api.post("/api/v1/tender-drafts/transcribe", files=files, headers=officer)
    assert off.status_code == 409
    no_ai = await api.post(
        "/api/v1/tender-drafts", json={"template_key": KEY, "text": OFFICER_TEXT}, headers=officer
    )
    assert no_ai.status_code == 409  # nothing is guessed when the AI is off

    ai.client = FakeLLM(answers={"transcribe": {"text": OFFICER_TEXT}})
    heard = await api.post("/api/v1/tender-drafts/transcribe", files=files, headers=officer)
    assert heard.status_code == 200 and heard.json() == {"text": OFFICER_TEXT}
    wrong = {"audio": ("note.txt", b"hello", "text/plain")}
    bad = await api.post("/api/v1/tender-drafts/transcribe", files=wrong, headers=officer)
    assert bad.status_code == 415


def test_a_real_prebid_meeting_fits_on_two_lines() -> None:
    prebid = (
        "Pre-bid meeting on 09.12.2026 at 15:00 in the office of the Executive Engineer, "
        "South Mumbai Electrical Division."
    )
    made = generate(TEMPLATE, {**VALUES, "prebid": prebid})
    assert made.ok
    assert "Executive Engineer, South Mumbai" in " ".join(pdf_text(made.files["notice"]))


async def test_form_in_steps_without_ai(api: httpx.AsyncClient, officer: dict[str, str]) -> None:
    """The form path: pick a template, fill a few fields per step, generate. No AI needed."""
    listed = (await api.get("/api/v1/tender-drafts/templates", headers=officer)).json()
    steps = next(t for t in listed if t["key"] == KEY)["steps"]
    assert steps[0]["fields"] == ["notice_no", "financial_year", "estimate_no"]
    in_steps = [n for s in steps for n in s["fields"]]
    assert sorted(in_steps) == sorted(f.name for f in TEMPLATE.fields)  # each field once

    created = await api.post("/api/v1/tender-drafts", json={"template_key": KEY}, headers=officer)
    assert created.status_code == 201, created.text  # works with the AI switched off
    draft = created.json()
    base = f"/api/v1/tender-drafts/{draft['id']}"
    for step in steps:
        answers = {n: VALUES[n] for n in step["fields"] if n in VALUES}
        saved = await api.patch(
            f"{base}/fields", json={"values": answers, "revision": draft["revision"]},
            headers=officer,
        )  # fmt: skip
        assert saved.status_code == 200, saved.text
        draft = saved.json()
        assert not set(step["fields"]) & set(draft["errors"])  # this step is complete
    assert draft["ready_to_generate"]
    version = await api.post(f"{base}/generate", headers=officer)
    assert version.status_code == 201 and all(c["ok"] for c in version.json()["checks"])


def test_steps_must_cover_every_field_once() -> None:
    from app.modules.drafting.documents.template import _steps

    names = ["a", "b", "c"]
    assert _steps({}, names, "t")[0].fields == names
    ok = {"steps": [{"key": "x", "title": "X", "fields": ["a", "b"]},
                    {"key": "y", "title": "Y", "fields": ["c"]}]}  # fmt: skip
    assert [s.key for s in _steps(ok, names, "t")] == ["x", "y"]
    with pytest.raises(ValueError, match="missing"):
        _steps({"steps": [{"key": "x", "title": "X", "fields": ["a", "b"]}]}, names, "t")
