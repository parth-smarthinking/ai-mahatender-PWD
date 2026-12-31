"""Changing the Word files of a version in the app before the PDF is made."""

import io
import uuid
from datetime import UTC, datetime
from typing import Any

import docx
import httpx
import jwt
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.infrastructure.office import editor
from app.infrastructure.storage.s3 import Storage
from app.models import AuditLog, Tender, TenderDraft, TenderDraftVersion
from app.modules.drafting.documents import edited
from app.modules.drafting.documents.assemble import Printed
from app.modules.drafting.documents.pdf_fill import pdf_text
from tests.test_word_documents import FACTS, needs_office
from tests.test_word_drafts import BASE, ITEMS, clauses, officer, save, start  # noqa: F401

FILES = "/api/v1/office/files"
LEGAL = "The contractor shall not sublet the work without the written approval of the Engineer."


def word(*lines: str) -> bytes:
    doc = docx.Document()
    for line in lines:
        doc.add_paragraph(line)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def lines_of(data: bytes) -> list[str]:
    return [p.text for p in docx.Document(io.BytesIO(data)).paragraphs]


# --- what was changed -----------------------------------------------------------------------


def test_every_change_is_listed_with_what_it_touches() -> None:
    legal = [Printed("1", "conditions", "Clause 26", LEGAL, locked=True)]
    tokens = {"emd": "8571", "name_of_work": "Lift at the Old Customs House"}
    before = word("Earnest money Rs. 8571/-", LEGAL, "Same", "Goes away")
    after = word("Earnest money Rs. 9000/-", LEGAL.replace("not ", ""), "Same", "", "Is new")
    found = edited.changes("dtp", before, after, legal, tokens)
    assert [(c["before"], c["after"]) for c in found] == [
        ("Earnest money Rs. 8571/-", "Earnest money Rs. 9000/-"),
        (LEGAL, LEGAL.replace("not ", "")),
        ("Goes away", "Is new"),
    ]
    assert [c["locked"] for c in found] == [False, True, False]
    assert [c["values"] for c in found] == [["emd"], [], []]


def test_spacing_and_page_numbers_are_no_changes() -> None:
    assert edited.changes("dtp", word("A  b", "c"), word("A b", "", "c "), [], {}) == []


# --- the editor's address and key -----------------------------------------------------------


@pytest.fixture
def office(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "office_url", "http://office:9980")
    monkeypatch.setattr(settings, "office_public_url", "http://localhost:9980")
    monkeypatch.setattr(settings, "office_callback_url", "http://api:8000")
    monkeypatch.setattr(editor, "_page", lambda: "/browser/abc/cool.html")


@pytest.fixture
async def made(
    api: httpx.AsyncClient, officer: dict[str, str], db_session: AsyncSession,  # noqa: F811
    test_storage: Storage, clauses: None,  # noqa: F811
) -> dict[str, Any]:  # fmt: skip
    """A version whose Word files wait for the officer, without LibreOffice."""
    draft = await start(api, officer, work_types=["ei"])
    row = await db_session.get(TenderDraft, uuid.UUID(draft["id"]))
    assert row is not None
    files = {}
    for doc in ("dtp", "notice"):
        for name in (doc, f"{doc}_made"):
            files[name] = f"tender-drafts/{row.id}/v1/{name}.docx"
            test_storage.put(files[name], io.BytesIO(word("First", "Second")), "x")
    version = TenderDraftVersion(
        id=uuid.uuid4(), draft_id=row.id, number=1, draft_revision=row.revision, values={},
        preview_files={}, inserted={}, checks=[], created_at=datetime.now(UTC), engine="word",
        printed_clauses=[], word_files=files, word_revision=1, word_saved_at=datetime.now(UTC),
    )  # fmt: skip
    db_session.add(version)
    await db_session.flush()
    return {"draft": row, "version": version, "base": f"{BASE}/{row.id}/versions/1"}


async def key_for(
    api: httpx.AsyncClient, officer: dict[str, str], made: dict[str, Any],  # noqa: F811
) -> dict[str, str]:  # fmt: skip
    opened = await api.post(f"{made['base']}/editor/dtp", headers=officer)
    assert opened.status_code == 200, opened.text
    assert opened.json()["access_token"] not in opened.json()["url"]
    return {"access_token": opened.json()["access_token"]}


async def test_the_editor_reads_and_saves_one_document(
    api: httpx.AsyncClient, officer: dict[str, str], db_session: AsyncSession,  # noqa: F811
    office: None, made: dict[str, Any], test_storage: Storage,
) -> None:  # fmt: skip
    version = made["version"]
    file = f"{FILES}/{version.id}-dtp"
    opened = (await api.post(f"{made['base']}/editor/dtp?language=mr", headers=officer)).json()
    assert opened["url"].startswith("http://localhost:9980/browser/abc/cool.html?WOPISrc=http%3A")
    assert "lang=mr" in opened["url"]
    key = {"access_token": opened["access_token"]}

    about = (await api.get(file, params=key)).json()
    assert about["UserCanWrite"] and about["DisableExport"] and about["Size"] > 0
    assert lines_of((await api.get(f"{file}/contents", params=key)).content) == ["First", "Second"]

    before = version.word_files["dtp"]
    at = {"X-COOL-WOPI-Timestamp": about["LastModifiedTime"]}
    new = word("First", "Changed")
    saved = await api.post(f"{file}/contents", params=key, content=new, headers=at)
    assert saved.status_code == 200, saved.text
    assert lines_of((await api.get(f"{file}/contents", params=key)).content)[1] == "Changed"
    assert not test_storage.exists(before)  # replaced
    assert lines_of(test_storage.read(version.word_files["dtp_made"]))[1] == "Second"  # kept

    # Someone else saved since: the editor is told, nothing is overwritten
    late = await api.post(f"{file}/contents", params=key, content=word("Late"), headers=at)
    assert (late.status_code, late.json()) == (409, {"COOLStatusCode": 1010})
    at = {"X-COOL-WOPI-Timestamp": saved.json()["LastModifiedTime"]}
    again = await api.post(f"{file}/contents", params=key, content=new, headers=at)
    assert again.status_code == 200
    assert (await api.post(f"{file}/contents", params=key, content=b"no")).status_code == 415

    shown = (await api.get(made["base"], headers=officer)).json()["word"]
    assert shown["edited"] and shown["editable"] and not shown["pdf_ready"]
    log = await db_session.scalars(select(AuditLog.action).where(AuditLog.entity_id
                                                                 == made["draft"].id))  # fmt: skip
    assert list(log).count("tender_draft.word_edited") == 1  # not one for every save


async def test_a_key_opens_nothing_else(
    api: httpx.AsyncClient, officer: dict[str, str], office: None,  # noqa: F811
    made: dict[str, Any], db_session: AsyncSession,
) -> None:  # fmt: skip
    version = made["version"]
    key = await key_for(api, officer, made)
    assert (await api.get(f"{FILES}/{version.id}-notice", params=key)).status_code == 401
    assert (await api.get(f"{FILES}/{uuid.uuid4()}-dtp", params=key)).status_code == 401
    # It is no sign-in, and a sign-in is no key
    as_login = {"Authorization": f"Bearer {key['access_token']}"}
    assert (await api.get("/api/v1/auth/me", headers=as_login)).status_code == 401
    login = {"access_token": officer["Authorization"].removeprefix("Bearer ")}
    assert (await api.get(f"{FILES}/{version.id}-dtp", params=login)).status_code == 401
    old = jwt.decode(key["access_token"], options={"verify_signature": False}) | {"exp": 1}
    secret = get_settings().jwt_secret_key.get_secret_value()
    ended = {"access_token": jwt.encode(old, secret, algorithm="HS256")}
    assert (await api.get(f"{FILES}/{version.id}-dtp", params=ended)).status_code == 401
    for file in (f"{version.id}-boq", "x", f"{version.id}"):
        assert (await api.get(f"{FILES}/{file}", params=key)).status_code == 401


async def test_the_key_ends_with_the_approval_and_with_the_values(
    api: httpx.AsyncClient, officer: dict[str, str], office: None,  # noqa: F811
    made: dict[str, Any], db_session: AsyncSession,
) -> None:  # fmt: skip
    file = f"{FILES}/{made['version'].id}-dtp"
    key = await key_for(api, officer, made)
    made["draft"].revision += 1
    await db_session.flush()
    assert (await api.get(file, params=key)).json()["UserCanWrite"] is False
    refused = await api.post(f"{file}/contents", params=key, content=word("x"))
    assert refused.status_code == 409
    for call in ("editor/dtp", "pdf"):
        assert (await api.post(f"{made['base']}/{call}", headers=officer)).status_code == 409


async def test_nothing_is_approved_before_its_pdf_and_its_changes_were_seen(
    api: httpx.AsyncClient, officer: dict[str, str], made: dict[str, Any],  # noqa: F811
    db_session: AsyncSession,
) -> None:  # fmt: skip
    version, yes = made["version"], {"confirm": True}
    no_pdf = await api.post(f"{made['base']}/approve", json=yes, headers=officer)
    assert no_pdf.status_code == 409 and "PDF" in no_pdf.json()["detail"]
    version.pdf_revision = 1
    version.word_changes = [
        {"document": "dtp", "before": "a", "after": "b", "locked": False, "values": []}
    ]
    await db_session.flush()
    unseen = await api.post(f"{made['base']}/approve", json=yes, headers=officer)
    assert unseen.status_code == 409 and "Confirm the changes" in unseen.json()["detail"]


async def test_without_the_editor_nothing_waits(
    api: httpx.AsyncClient, officer: dict[str, str], made: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    monkeypatch.setattr(get_settings(), "office_url", "")  # whatever this PC's .env says
    refused = await api.post(f"{made['base']}/editor/dtp", headers=officer)
    assert refused.status_code == 503


# --- the whole way --------------------------------------------------------------------------


@needs_office
async def test_edit_then_pdf_then_approval(
    api: httpx.AsyncClient, officer: dict[str, str], office: None,  # noqa: F811
    db_session: AsyncSession, clauses: None,  # noqa: F811
) -> None:  # fmt: skip
    draft = await start(api, officer, work_types=["ei"])
    await save(api, officer, draft, {**FACTS, "items": {"ei": ITEMS["ei"]}})
    base = f"{BASE}/{draft['id']}"
    first = await api.post(f"{base}/generate?word_first=true", headers=officer)
    assert first.status_code == 201, first.text
    assert first.json()["previews"] == [] and first.json()["word"]["editable"]
    tender = select(Tender).where(Tender.draft_id == uuid.UUID(draft["id"]))
    assert await db_session.scalar(tender) is None  # only with the PDF

    one = f"{base}/versions/1"
    untouched = await api.post(f"{one}/pdf", headers=officer)
    assert untouched.status_code == 200, untouched.text
    assert untouched.json()["word"]["changes"] == [] and untouched.json()["word"]["pdf_ready"]
    assert all(c["ok"] for c in untouched.json()["checks"])
    assert untouched.json()["previews"] == ["dtp", "notice"]
    assert await db_session.scalar(tender) is not None

    opened = (await api.post(f"{one}/editor/dtp", headers=officer)).json()
    version = await db_session.scalar(select(TenderDraftVersion))
    assert version is not None
    file, key = f"{FILES}/{version.id}-dtp/contents", {"access_token": opened["access_token"]}
    doc = docx.Document(io.BytesIO((await api.get(file, params=key)).content))
    doc.add_paragraph("The officer added this sentence.")
    costly = next(
        p for t in doc.tables for r in t.rows for c in r.cells for p in c.paragraphs
        if f"{version.values['estimated_cost']}/-" in p.text
    )  # fmt: skip
    costly.runs[0].text, costly.runs[-1].text = "Rs. 5/-", ""
    out = io.BytesIO()
    doc.save(out)
    assert (await api.post(file, params=key, content=out.getvalue())).status_code == 200
    assert not (await api.get(one, headers=officer)).json()["word"]["pdf_ready"]

    now = (await api.post(f"{one}/pdf", headers=officer)).json()
    changes = now["word"]["changes"]
    assert changes[-1]["after"] == "The officer added this sentence."
    assert changes[0]["values"] == ["estimated_cost"]
    warned = {c["check"] for c in now["checks"] if c["level"] == "warning"}
    assert "estimated_cost_consistent" in warned and "emd_consistent" not in warned
    assert all(c["ok"] for c in now["checks"])  # listed, but it is the officer's decision
    preview = " ".join(pdf_text((await api.get(f"{one}/preview/dtp", headers=officer)).content))
    assert "The officer added this sentence." in preview

    yes = {"confirm": True, "accept_changes": True}
    approved = await api.post(f"{one}/approve", json=yes, headers=officer)
    assert approved.status_code == 200, approved.text
    final = " ".join(pdf_text((await api.get(f"{one}/download/dtp", headers=officer)).content))
    assert "The officer added this sentence." in final and "NOT APPROVED" not in final
    assert (await api.post(file, params=key, content=out.getvalue())).status_code == 409
