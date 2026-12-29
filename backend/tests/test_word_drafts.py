"""A draft with a setup, through the API: setup, calculated values, items by kind of work,
documents, approval, the tender's checklist, and checking an edited Word file."""

import io
from pathlib import Path
from typing import Any

import docx
import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.ai.llm import FakeLLM
from app.infrastructure.office import convert
from app.models import Clause, Criterion, Tender, TenderDraftVersion, UserRole
from app.modules.clauses.importing import import_master
from app.modules.drafting.documents.pdf_fill import pdf_text
from app.modules.drafting.intake import intake_schema
from tests.conftest import AIBox
from tests.helpers import auth, make_department, make_user
from tests.test_word_documents import CLAUSES, FACTS, item, needs_office, template_for

BASE = "/api/v1/tender-drafts"
SETUP = {"division": "south_mumbai", "office": "city", "work_types": ["ei", "cctv"]}
ITEMS = {"ei": [item(1200, 140), item("2350.50", 60)], "cctv": [item(8450, 24)]}


@pytest.fixture
async def officer(api: httpx.AsyncClient, db_session: AsyncSession) -> dict[str, str]:
    department = await make_department(db_session, "WORD")
    department.name = "South Mumbai Electrical Division"
    await make_user(db_session, "officer@word.test", UserRole.TENDER_OFFICER, department)
    return await auth(api, "officer@word.test")


@pytest.fixture
async def clauses(db_session: AsyncSession) -> None:
    report = await import_master(db_session, "south_mumbai", "A", CLAUSES)
    assert report.created == len(CLAUSES)
    await db_session.flush()


async def start(api: httpx.AsyncClient, officer: dict[str, str], **more: Any) -> dict[str, Any]:
    made = await api.post(BASE, json={**SETUP, **more}, headers=officer)
    assert made.status_code == 201, made.text
    return dict(made.json())


async def save(
    api: httpx.AsyncClient, officer: dict[str, str], draft: dict[str, Any], values: dict[str, Any]
) -> dict[str, Any]:
    saved = await api.patch(
        f"{BASE}/{draft['id']}/fields",
        json={"values": values, "revision": draft["revision"]}, headers=officer,
    )  # fmt: skip
    assert saved.status_code == 200, saved.text
    return dict(saved.json())


async def test_what_can_be_picked(api: httpx.AsyncClient, officer: dict[str, str]) -> None:
    options = (await api.get(f"{BASE}/setup-options", headers=officer)).json()
    mumbai = next(o for o in options if o["division"] == "south_mumbai")
    assert mumbai["yours"] and mumbai["formats"][0]["key"] == "A"
    assert {o["key"] for o in mumbai["offices"]} >= {"city", "malabar_hill"}
    works = {w["key"]: w for w in mumbai["work_types"]}
    assert set(works) >= {"ei", "cctv", "lift", "fire", "hvac", "manpower", "solar"}
    assert works["manpower"]["manpower"] and not works["maintenance"]["sub_work"]
    # The old formats are still offered as before
    listed = (await api.get(f"{BASE}/templates", headers=officer)).json()
    assert "dhule_b1_v1" in {t["key"] for t in listed}


@pytest.mark.parametrize(
    "body",
    [
        {}, {"division": "south_mumbai"}, {**SETUP, "template_key": "dhule_b1_v1"},
        {**SETUP, "work_types": ["boats"]}, {**SETUP, "work_types": ["ei", "ei"]},
        {**SETUP, "office": "nowhere"}, {**SETUP, "dtp_format": "Z"},
        {**SETUP, "division": "../../etc"},
    ],
)  # fmt: skip
async def test_a_wrong_setup_is_refused(
    api: httpx.AsyncClient, officer: dict[str, str], body: dict[str, Any]
) -> None:
    assert (await api.post(BASE, json=body, headers=officer)).status_code == 422


async def test_values_are_worked_out_and_can_be_changed(
    api: httpx.AsyncClient, officer: dict[str, str], clauses: None
) -> None:
    draft = await start(api, officer)
    assert draft["template_key"] == "south_mumbai/A" and draft["setup"]["dtp_format"] == "A"
    assert draft["setup"]["work_types"] == ["ei", "cctv"]
    steps = [s["key"] for s in draft["steps"]]
    assert steps.index("cctv") == steps.index("work") + 1
    assert {f["name"] for f in draft["form_fields"]} == {n for s in draft["steps"]
                                                         for n in s["fields"]}  # fmt: skip
    assert draft["calculated"]["time_limit"]["value"] == "6 Months"
    assert "emd" not in draft["calculated"]
    assert draft["requirements"][0]["code"] == "C1"
    shown = {(c["section"], c["title"]) for c in draft["clauses_preview"]}
    assert ("cover", "Cover page") in shown
    assert not [t for _, t in shown if t.startswith("Lift")]

    # one kind of work at a time: the other one stays
    draft = await save(api, officer, draft, {**FACTS, "items": {"ei": ITEMS["ei"]}})
    assert "CCTV" in draft["errors"]["items"]
    draft = await save(api, officer, draft, {"items": {"cctv": ITEMS["cctv"]}})
    assert "items" not in draft["errors"]
    assert [(w["title"], w["items_count"], w["subtotal"]) for w in draft["sub_works"]] == [
        ("Electrical installation (EI)", 2, "309030.00"), ("CCTV", 1, "202800.00"),
    ]  # fmt: skip
    assert draft["fields"]["emd"] == {
        "value": "5118", "source": "rule",
        "rule": "1% of the estimated cost, to the nearest rupee",
    }  # fmt: skip
    assert draft["ready_to_generate"], draft["errors"]

    draft = await save(api, officer, draft, {"emd": "6000"})
    assert draft["calculated"]["emd"] == {
        "value": "6000", "overridden": True,
        "rule": "1% of the estimated cost, to the nearest rupee",
    }  # fmt: skip
    assert draft["ready_to_generate"] and draft["warnings"][0]["field"] == "emd"
    # the others follow a change of the items; the officer's own value does not
    draft = await save(api, officer, draft, {"items": {"cctv": [item(1000000)]}})
    assert draft["fields"]["estimated_cost"]["value"] == "1309030"
    assert draft["fields"]["security_deposit"]["value"] == "27000"
    assert draft["fields"]["emd"]["value"] == "6000"
    draft = await save(api, officer, draft, {"emd": None})  # back to the rule
    assert draft["fields"]["emd"]["value"] == "13090"


@pytest.mark.parametrize(
    "values",
    [
        {"items": [item(1)]}, {"items": {"lift": [item(1)]}}, {"requirements": "C1"},
        {"emd": [{"a": 1}]}, {"weather": "wet"},
    ],
)  # fmt: skip
async def test_values_in_another_form_are_refused(
    api: httpx.AsyncClient, officer: dict[str, str], values: dict[str, Any]
) -> None:
    draft = await start(api, officer)
    refused = await api.patch(
        f"{BASE}/{draft['id']}/fields",
        json={"values": values, "revision": draft["revision"]}, headers=officer,
    )  # fmt: skip
    assert refused.status_code == 422


async def test_the_setup_can_change_before_the_first_documents(
    api: httpx.AsyncClient, officer: dict[str, str], db_session: AsyncSession, clauses: None
) -> None:
    draft = await start(api, officer)
    draft = await save(api, officer, draft, {**FACTS, "cctv_cameras": "24", "items": ITEMS})
    assert draft["requirements"][0]["included"] is True and "limits" in draft["requirements"][0]
    own = {"code": "X90", "title": "My own", "custom": True}
    rows = [{**draft["requirements"][0], "included": False}, *draft["requirements"][1:], own]
    draft = await save(api, officer, draft, {"requirements": rows})
    url = f"{BASE}/{draft['id']}/setup"
    changed = await api.patch(
        url, json={"revision": draft["revision"], "office": "malabar_hill",
                   "work_types": ["lift", "ei"]}, headers=officer,
    )  # fmt: skip
    assert changed.status_code == 200, changed.text
    new = changed.json()
    assert sorted(new["dropped_fields"]) == ["cctv_cameras", "items.cctv"]
    assert new["fields"]["items"]["value"].keys() == {"ei"}
    assert new["fields"]["notice_no"]["value"] == "31"
    codes = [r["code"] for r in new["requirements"]]
    assert "X90" in codes and "X21" in codes  # the officer's row stays, the lift's is added
    assert new["fields"]["class_of_contractor"]["source"] == "template"
    assert "Lift Contractor License" in new["fields"]["class_of_contractor"]["value"]

    stale = await api.patch(url, json={"revision": draft["revision"], "work_types": ["ei"]},
                            headers=officer)  # fmt: skip
    assert stale.status_code == 409
    history = (await api.get(f"{BASE}/{draft['id']}/history", headers=officer)).json()
    entry = next(h for h in history if h["action"] == "tender_draft.setup_changed")
    assert entry["before"]["dropped"]["cctv_cameras"] == "24"

    db_session.add(
        TenderDraftVersion(draft_id=draft["id"], number=1, draft_revision=1, values={},
                           preview_files={}, inserted={}, checks=[],
                           created_at=(await db_session.scalar(select(Clause.created_at).limit(1))))
    )  # fmt: skip
    await db_session.flush()
    late = await api.patch(url, json={"revision": new["revision"], "work_types": ["ei"]},
                           headers=officer)  # fmt: skip
    assert late.status_code == 409 and "new draft" in late.json()["detail"]


async def test_the_ai_reads_single_values_only(
    api: httpx.AsyncClient, officer: dict[str, str], ai: AIBox, clauses: None
) -> None:
    template = template_for(["ei"])
    names = intake_schema(template)["properties"]["fields"]["required"]
    assert "notice_no" in names
    assert not {"items", "requirements", "estimated_cost"} & set(names)
    empty: dict[str, Any] = {"value": None, "quote": None, "confidence": 0.0}
    fields = {n: dict(empty) for n in names}
    fields["emd"] = {"value": "9000", "quote": "EMD Rs. 9,000", "confidence": 0.95}
    ai.client = FakeLLM(answers={"tender_intake": {"fields": fields, "unclear": []}})
    draft = await start(api, officer, work_types=["ei"], text="Lights. EMD Rs. 9,000")
    draft = await save(api, officer, draft, {"items": {"ei": [item(857092)]}})
    assert draft["fields"]["emd"]["value"] == "9000"  # the officer said so
    assert draft["fields"]["security_deposit"]["value"] == "18000"


async def test_no_clauses_yet(api: httpx.AsyncClient, officer: dict[str, str]) -> None:
    draft = await start(api, officer)
    await save(api, officer, draft, {**FACTS, "items": ITEMS})
    made = await api.post(f"{BASE}/{draft['id']}/generate", headers=officer)
    assert made.status_code == 422 and "no clauses yet" in made.text


async def test_without_libreoffice_the_officer_is_told_so(
    api: httpx.AsyncClient, officer: dict[str, str], db_session: AsyncSession, clauses: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.setattr(convert.shutil, "which", lambda _: None)
    monkeypatch.setattr(convert, "WINDOWS", Path("nowhere"))
    draft = await start(api, officer)
    await save(api, officer, draft, {**FACTS, "items": ITEMS})
    made = await api.post(f"{BASE}/{draft['id']}/generate", headers=officer)
    assert made.status_code == 503 and "LibreOffice is not installed" in made.json()["detail"]
    query = select(TenderDraftVersion).where(TenderDraftVersion.draft_id == draft["id"])
    assert await db_session.scalar(query) is None  # no half-made version is left


@needs_office
async def test_from_setup_to_approved_documents(
    api: httpx.AsyncClient, officer: dict[str, str], db_session: AsyncSession, clauses: None
) -> None:
    draft = await start(api, officer)
    # One usual requirement is unticked, and the officer adds one of their own with a note
    unticked = next(r for r in draft["requirements"] if r["check"] is None)
    own = {"code": "U1", "title": "OEM authorisation", "check": None, "custom": True,
           "documents": ["OEM letter"],
           "params": {"note": "Dated within three months."}}  # fmt: skip
    rows = [{**r, "included": r["code"] != unticked["code"]} for r in draft["requirements"]]
    facts = {**FACTS, "items": ITEMS, "requirements": [*rows, own]}
    draft = await save(api, officer, draft, facts)
    kept = {r["code"]: r["included"] for r in draft["requirements"]}
    assert kept[unticked["code"]] is False and kept["U1"] is True
    base = f"{BASE}/{draft['id']}"
    made = await api.post(f"{base}/generate", headers=officer)
    assert made.status_code == 201, made.text
    version = made.json()
    assert all(c["ok"] for c in version["checks"]), [c for c in version["checks"] if not c["ok"]]
    warned = [c["check"] for c in version["checks"] if c["level"] == "warning"]
    assert warned == ["unused_combination"]
    assert version["previews"] == ["dtp", "notice"] and version["downloads"] == []
    assert {"page", "line"} <= version["checks"][0].keys()
    emd = [i for i in version["inserted"]["dtp"] if i["field"] == "emd"]
    assert emd and emd[0]["page"] and emd[0]["label"] == "Earnest money deposit (Rs.)"

    # The tender and its checklist
    tender = await db_session.scalar(select(Tender).where(Tender.draft_id == draft["id"]))
    assert tender is not None and tender.completion_months == 6
    query = select(Criterion).where(Criterion.tender_id == tender.id)
    criteria = {c.code: c for c in await db_session.scalars(query)}
    assert set(criteria) == {code for code, asked in kept.items() if asked}
    assert {c.source for c in criteria.values()} == {"draft_form"}
    assert criteria["C3"].params == {"percent_of_estimated_cost": 75, "turnover_years": 5}
    assert criteria["X2"].params["required_amount"] == 5118.0
    assert criteria["X20"].check is None and criteria["X20"].evidence_doc_types == []

    # A clause is edited between the preview and the approval: the previewed text is approved
    clause = await db_session.scalar(select(Clause).where(Clause.title == "Cover page"))
    assert clause is not None
    clause.text += "\n\nADDED LATER"
    criteria["C3"].title = "Changed in the checklist"
    await db_session.flush()

    approved = await api.post(f"{base}/versions/1/approve", json={"confirm": True}, headers=officer)
    assert approved.status_code == 200, approved.text
    assert approved.json()["downloads"] == ["boq", "dtp", "notice"]
    assert approved.json()["files"] == {
        "boq": ["xls"], "dtp": ["pdf", "docx"], "notice": ["pdf", "docx"]
    }  # fmt: skip
    await db_session.refresh(criteria["C3"])
    assert criteria["C3"].title == "Changed in the checklist"  # the form's list did not change

    link = f"{base}/versions/1/download"
    final = await api.get(f"{link}/dtp", headers=officer)
    text = " ".join(pdf_text(final.content))
    assert "NOT APPROVED" not in text and "ADDED LATER" not in text
    assert "Dated within three months." in " ".join(text.split())
    # The notice is told from the DTP by its text
    notice = await api.get(f"{link}/notice?format=docx", headers=officer)
    same = await api.post(f"{base}/check-upload", headers=officer,
                          files={"file": ("any.docx", notice.content)})  # fmt: skip
    assert same.json()["ok"] and {c["document"] for c in same.json()["checks"]} == {"notice"}
    word = await api.get(f"{link}/dtp?format=docx", headers=officer)
    assert word.headers["content-disposition"].endswith("Notice31_dtp.docx")
    assert (await api.get(f"{link}/boq?format=docx", headers=officer)).status_code == 404

    edited = docx.Document(io.BytesIO(word.content))
    edited.add_paragraph("The lift shall be tested.")
    out = io.BytesIO()
    edited.save(out)
    checked = await api.post(f"{base}/check-upload", headers=officer,
                             files={"file": ("dtp.docx", out.getvalue())})  # fmt: skip
    assert checked.status_code == 200, checked.text
    wrong = [c for c in checked.json()["checks"] if not c["ok"]]
    assert [c["check"] for c in wrong] == ["no_wrong_work"] and not checked.json()["ok"]
    bad = await api.post(f"{base}/check-upload", headers=officer,
                         files={"file": ("dtp.docx", b"hello")})  # fmt: skip
    assert bad.status_code == 415


@needs_office
async def test_documents_with_a_wrong_sentence_do_not_become_a_tender(
    api: httpx.AsyncClient, officer: dict[str, str], db_session: AsyncSession, clauses: None
) -> None:
    clause = await db_session.scalar(select(Clause).where(Clause.title == "Cover page"))
    assert clause is not None
    clause.text += "\n\nWork at Jal Vihar bungalow"
    draft = await start(api, officer, work_types=["ei"])
    await save(api, officer, draft, {**FACTS, "items": {"ei": ITEMS["ei"]}})
    base = f"{BASE}/{draft['id']}"
    version = (await api.post(f"{base}/generate", headers=officer)).json()
    wrong = [c for c in version["checks"] if not c["ok"]]
    assert [(c["check"], c["page"]) for c in wrong] == [("no_old_place", 1)]
    refused = await api.post(f"{base}/versions/1/approve", json={"confirm": True}, headers=officer)
    assert refused.status_code == 409
    now = (await api.get(base, headers=officer)).json()
    assert now["tender"] is None and "failed their checks" in now["tender_problem"]
