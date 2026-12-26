"""Feature B: the bidder's pre-submission check. Facts come from the golden answers (no AI)."""

import io
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Criterion,
    Document,
    DocumentStatus,
    Precheck,
    TenderChecklist,
    UserRole,
)
from app.modules.checklists.versions import snapshot
from tests.conftest import RecordingQueue
from tests.helpers import NIT_PDF, TENDER_BODY, auth, make_department, make_user
from tests.test_evaluation import GOLDEN, golden_documents

LOW = 0.6


@pytest.fixture
async def setup(api: httpx.AsyncClient, db_session: AsyncSession) -> dict[str, Any]:
    pwd = await make_department(db_session, "PWD_ELECTRICAL")
    await make_user(db_session, "officer@pwd.test", UserRole.TENDER_OFFICER, pwd)
    await make_user(db_session, "admin@pwd.test", UserRole.ADMIN, pwd)
    officer = await auth(api, "officer@pwd.test")
    body = {**TENDER_BODY, "bid_submission_end": "2026-12-15T17:00:00+05:30"}
    tender = (await api.post("/api/v1/tenders", json=body, headers=officer)).json()
    base = f"/api/v1/tenders/{tender['id']}"
    await api.post(f"{base}/criteria/from-template", headers=officer)
    published = await api.post(f"{base}/publish", headers=officer)
    assert published.status_code == 200 and published.json()["status"] == "published"
    return {
        "tender": tender,
        "base": base,
        "officer": officer,
        "admin": await auth(api, "admin@pwd.test"),
    }


async def bidder_for(api: httpx.AsyncClient, session: AsyncSession, code: str) -> dict[str, str]:
    """A bidder account for golden bidder `code`, with its firm registered."""
    golden = GOLDEN["bidders"][code]
    email = f"{code.lower()}@bidder.test"
    await make_user(session, email, UserRole.BIDDER)
    headers = await auth(api, email)
    firm = {"name": golden["name"], "pan": golden["criteria"]["C7"]["pan"]}
    assert (await api.post("/api/v1/bidder/company", json=firm, headers=headers)).status_code == 201
    return headers


async def precheck_with_golden_files(
    api: httpx.AsyncClient, session: AsyncSession, setup: dict[str, Any], code: str
) -> dict[str, Any]:
    headers = await bidder_for(api, session, code)
    created = await api.post(
        f"/api/v1/bidder/tenders/{setup['tender']['id']}/prechecks", headers=headers
    )
    assert created.status_code == 201, created.text
    precheck_id = uuid.UUID(created.json()["id"])
    for filename, doc_type, fields in golden_documents(code):
        blurry = [n for n, f in fields.items() if f["confidence"] < LOW]
        session.add(
            Document(
                tender_id=uuid.UUID(setup["tender"]["id"]),
                precheck_id=precheck_id,
                original_filename=filename,
                storage_key=f"test/{uuid.uuid4()}",
                content_type="application/pdf",
                size_bytes=1,
                sha256="0" * 64,
                status=DocumentStatus.PROCESSED,
                extracted={
                    "doc_type": doc_type,
                    "fields": fields,
                    "issues": [],
                    "low_confidence_fields": blurry,
                    "pages": [{"number": 1, "source": "image" if blurry else "text"}],
                },
            )
        )
    await session.flush()
    run = await api.post(f"/api/v1/bidder/prechecks/{precheck_id}/run", headers=headers)
    assert run.status_code == 200, run.text
    return {"headers": headers, "id": precheck_id, **run.json()}


EXPECTED_OVERALL = {
    "B1": "READY",
    "B2": "FIX_NEEDED",
    "B3": "FIX_NEEDED",
    "B4": "FIX_NEEDED",
    "B5": "FIX_NEEDED",
}


@pytest.mark.parametrize("code", ["B1", "B2", "B3", "B4", "B5"])
async def test_precheck_matches_the_golden_flags(
    api: httpx.AsyncClient, db_session: AsyncSession, setup: dict[str, Any], code: str
) -> None:
    result = (await precheck_with_golden_files(api, db_session, setup, code))["result"]
    assert result["overall"] == EXPECTED_OVERALL[code]
    assert result["missing_documents"] == []

    flagged = {
        d["filename"]: [f["code"] for f in d["flags"]] for d in result["documents"] if d["flags"]
    }
    golden = {g["flag"] for g in GOLDEN["precheck"][code]}
    assert {f for flags in flagged.values() for f in flags} == golden, flagged
    # every flag tells the bidder what to do
    assert all(f["advice"] for d in result["documents"] for f in d["flags"])

    # the criteria verdicts are the officer's rules: the same as the evaluation's golden answers
    statuses = {c["code"]: c["status"] for c in result["criteria"]}
    assert statuses == {c: v["status"] for c, v in GOLDEN["bidders"][code]["criteria"].items()}


async def test_b3_is_told_exactly_what_is_wrong(
    api: httpx.AsyncClient, db_session: AsyncSession, setup: dict[str, Any]
) -> None:
    result = (await precheck_with_golden_files(api, db_session, setup, "B3"))["result"]
    c1 = next(c for c in result["criteria"] if c["code"] == "C1")
    assert c1["reason"] == (
        "Electrical contractor licence expired on 30-09-2026, before the bid end date 15-12-2026"
    )
    licence = next(d for d in result["documents"] if d["filename"] == "01_licence.pdf")
    assert "Renew it" in licence["flags"][0]["advice"]


async def test_missing_documents_are_listed(
    api: httpx.AsyncClient, db_session: AsyncSession, setup: dict[str, Any]
) -> None:
    headers = await bidder_for(api, db_session, "B1")
    created = (
        await api.post(f"/api/v1/bidder/tenders/{setup['tender']['id']}/prechecks", headers=headers)
    ).json()
    result = (
        await api.post(f"/api/v1/bidder/prechecks/{created['id']}/run", headers=headers)
    ).json()["result"]
    assert result["overall"] == "FIX_NEEDED"
    assert "electrical_contractor_licence" in result["missing_documents"]
    assert "bid_capacity_statement" in result["missing_documents"]


async def test_each_requirement_is_shown_once_from_the_checklist_in_force(
    api: httpx.AsyncClient, db_session: AsyncSession, setup: dict[str, Any]
) -> None:
    """A tender keeps the officer's draft and every confirmed version of its checklist. The
    bidder is checked against the one that the officer uses: the version in force."""
    tender_id = uuid.UUID(setup["tender"]["id"])
    draft = list(
        await db_session.scalars(
            select(Criterion).where(Criterion.tender_id == tender_id).order_by(Criterion.code)
        )
    )
    headers = await bidder_for(api, db_session, "B1")
    precheck = await api.post(f"/api/v1/bidder/tenders/{tender_id}/prechecks", headers=headers)
    run = f"/api/v1/bidder/prechecks/{precheck.json()['id']}/run"

    async def titles() -> tuple[list[str], list[str]]:
        tender = await api.get(f"/api/v1/bidder/tenders/{tender_id}", headers=headers)
        checked = await api.post(run, headers=headers)
        shown = tender.raise_for_status().json()
        assert shown["criteria_source"] == "tender"
        result = checked.raise_for_status().json()["result"]
        return [c["title"] for c in shown["criteria"]], [c["title"] for c in result["criteria"]]

    of_draft = [c.title for c in draft]
    assert await titles() == (of_draft, of_draft)  # nothing is confirmed yet

    now = datetime.now(UTC)
    for version, superseded_at in ((1, now), (2, None)):
        checklist = TenderChecklist(
            tender_id=tender_id,
            version=version,
            sources=[],
            tender_values={
                "estimated_cost": setup["tender"]["estimated_cost"],
                "bid_end": "2026-12-15",
                "completion_months": 12,
                "closing_at": "2026-12-15T11:30:00+00:00",
            },
            confirmed_at=now,
            superseded_at=superseded_at,
        )
        db_session.add(checklist)
        await db_session.flush()
        for criterion in draft[: version + 1]:
            values = {**snapshot(criterion), "title": f"{criterion.code} in version {version}"}
            db_session.add(
                Criterion(
                    tender_id=tender_id,
                    checklist_id=checklist.id,
                    method=criterion.method,
                    sort_order=criterion.sort_order,
                    **values,
                )
            )
    await db_session.commit()
    in_force = [f"{c.code} in version 2" for c in draft[:3]]
    assert await titles() == (in_force, in_force)


async def test_upload_goes_through_the_normal_pipeline_and_waits(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    setup: dict[str, Any],
    queue: RecordingQueue,
) -> None:
    headers = await bidder_for(api, db_session, "B1")
    pid = (
        await api.post(f"/api/v1/bidder/tenders/{setup['tender']['id']}/prechecks", headers=headers)
    ).json()["id"]
    upload = await api.post(
        f"/api/v1/bidder/prechecks/{pid}/documents",
        headers=headers,
        files={"file": ("licence.pdf", io.BytesIO(NIT_PDF.read_bytes()), "application/pdf")},
    )
    assert upload.status_code == 201
    assert len(queue.job_ids) == 1  # inspected and read like any other upload
    run = (await api.post(f"/api/v1/bidder/prechecks/{pid}/run", headers=headers)).json()
    assert run["result"]["overall"] == "STILL_READING"
    assert run["result"]["still_reading"] == ["licence.pdf"]

    removed = await api.delete(
        f"/api/v1/bidder/prechecks/{pid}/documents/{upload.json()['document']['id']}",
        headers=headers,
    )
    assert removed.status_code == 204
    assert (await api.get(f"/api/v1/bidder/prechecks/{pid}", headers=headers)).json()["files"] == []


# --- privacy ------------------------------------------------------------------------------------


async def test_officers_never_see_precheck_files(
    api: httpx.AsyncClient, db_session: AsyncSession, setup: dict[str, Any]
) -> None:
    precheck = await precheck_with_golden_files(api, db_session, setup, "B1")
    doc_id = precheck["files"][0]["document_id"]
    for who in ("officer", "admin"):
        listed = (await api.get(f"{setup['base']}/documents", headers=setup[who])).json()
        assert listed == []  # the tender's own list never includes them
        assert (await api.get(f"/api/v1/documents/{doc_id}", headers=setup[who])).status_code == 404
        download = await api.get(f"/api/v1/documents/{doc_id}/download", headers=setup[who])
        assert download.status_code == 404


async def test_other_firms_cannot_see_my_precheck(
    api: httpx.AsyncClient, db_session: AsyncSession, setup: dict[str, Any]
) -> None:
    mine = await precheck_with_golden_files(api, db_session, setup, "B1")
    other = await bidder_for(api, db_session, "B2")
    assert (
        await api.get(f"/api/v1/bidder/prechecks/{mine['id']}", headers=other)
    ).status_code == 404
    assert (await api.get("/api/v1/bidder/prechecks", headers=other)).json() == []


async def test_bidders_have_no_officer_access(
    api: httpx.AsyncClient, db_session: AsyncSession, setup: dict[str, Any]
) -> None:
    headers = await bidder_for(api, db_session, "B1")
    assert (await api.get("/api/v1/tenders", headers=headers)).status_code == 403
    assert (await api.get(f"{setup['base']}/evaluation", headers=headers)).status_code == 403


# --- firms and tenders --------------------------------------------------------------------------


async def test_a_pan_can_be_claimed_only_once(
    api: httpx.AsyncClient, db_session: AsyncSession, setup: dict[str, Any]
) -> None:
    await bidder_for(api, db_session, "B1")
    await make_user(db_session, "impostor@bidder.test", UserRole.BIDDER)
    impostor = await auth(api, "impostor@bidder.test")
    firm = {"name": "Someone else", "pan": GOLDEN["bidders"]["B1"]["criteria"]["C7"]["pan"]}
    claim = await api.post("/api/v1/bidder/company", json=firm, headers=impostor)
    assert claim.status_code == 409 and "administrator" in claim.text
    # without a firm nothing works yet
    start = await api.post(
        f"/api/v1/bidder/tenders/{setup['tender']['id']}/prechecks", headers=impostor
    )
    assert start.status_code == 409


async def test_admin_links_an_account_to_a_registered_firm(
    api: httpx.AsyncClient, db_session: AsyncSession, setup: dict[str, Any]
) -> None:
    first = await bidder_for(api, db_session, "B1")
    company_id = (await api.get("/api/v1/bidder/company", headers=first)).json()["id"]
    colleague = await make_user(db_session, "colleague@bidder.test", UserRole.BIDDER)
    linked = await api.patch(
        f"/api/v1/users/{colleague.id}", json={"company_id": company_id}, headers=setup["admin"]
    )
    assert linked.status_code == 200
    headers = await auth(api, "colleague@bidder.test")
    assert (await api.get("/api/v1/bidder/company", headers=headers)).json()["id"] == company_id


async def test_only_published_tenders_are_visible(
    api: httpx.AsyncClient, db_session: AsyncSession, setup: dict[str, Any]
) -> None:
    headers = await bidder_for(api, db_session, "B1")
    draft = (
        await api.post(
            "/api/v1/tenders",
            json={**TENDER_BODY, "reference_no": "DRAFT-1"},
            headers=setup["officer"],
        )
    ).json()
    listed = [
        t["reference_no"] for t in (await api.get("/api/v1/bidder/tenders", headers=headers)).json()
    ]
    assert listed == [setup["tender"]["reference_no"]]
    assert (
        await api.get(f"/api/v1/bidder/tenders/{draft['id']}", headers=headers)
    ).status_code == 404

    # no criteria set yet: the bidder still sees the standard template rules and figures
    detail = (
        await api.get(f"/api/v1/bidder/tenders/{setup['tender']['id']}", headers=headers)
    ).json()
    assert detail["criteria_source"] == "tender"  # setup applied the template to the tender
    c3 = next(c for c in detail["criteria"] if c["code"] == "C3")
    assert c3["thresholds"]["min_average_turnover_inr"] == "6727250.00"
    assert c3["documents_needed"] == ["turnover_ca_certificate"]


async def test_template_rules_are_used_before_the_officer_sets_criteria(
    api: httpx.AsyncClient, db_session: AsyncSession, setup: dict[str, Any]
) -> None:
    body = {
        **TENDER_BODY,
        "reference_no": "NO-CRITERIA-1",
        "bid_submission_end": "2026-12-15T17:00:00+05:30",
    }
    bare = (await api.post("/api/v1/tenders", json=body, headers=setup["officer"])).json()
    await api.post(f"/api/v1/tenders/{bare['id']}/publish", headers=setup["officer"])
    headers = await bidder_for(api, db_session, "B2")
    detail = (await api.get(f"/api/v1/bidder/tenders/{bare['id']}", headers=headers)).json()
    assert detail["criteria_source"] == "template"
    assert len(detail["criteria"]) == 8
    assert await db_session.get(Precheck, uuid.uuid4()) is None  # nothing was saved for it


def test_fields_used_covers_every_field_the_rules_read() -> None:
    """Every field the golden documents need for the rules is listed in FIELDS_USED, so the
    pre-check never ignores an unreadable detail that a rule depends on."""
    from app.criteria.rules import FIELDS_USED

    for code in GOLDEN["bidders"]:
        for _, doc_type, fields in golden_documents(code):
            used = FIELDS_USED[doc_type]
            assert used <= set(fields) | {"supervisor_name"}, (doc_type, used - set(fields))


async def test_unread_field_that_no_rule_uses_is_not_flagged(
    api: httpx.AsyncClient, db_session: AsyncSession, setup: dict[str, Any]
) -> None:
    precheck = await precheck_with_golden_files(api, db_session, setup, "B1")
    gst = await db_session.scalar(
        __import__("sqlalchemy")
        .select(Document)
        .where(Document.precheck_id == precheck["id"], Document.original_filename == "04_gst.pdf")
    )
    assert gst is not None
    gst.extracted = {**gst.extracted, "low_confidence_fields": ["registration_date"]}
    await db_session.flush()
    run = await api.post(
        f"/api/v1/bidder/prechecks/{precheck['id']}/run", headers=precheck["headers"]
    )
    assert run.json()["result"]["overall"] == "READY"
