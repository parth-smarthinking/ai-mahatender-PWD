"""Tenders, bids and document uploads through the API."""

import hashlib
import io
import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.storage.s3 import Storage
from app.models import AuditLog, Bid, Company, Document, Job, Tender, UserRole
from app.modules.documents.upload import clean_filename
from app.modules.documents.validation import PDF, UploadRejected, check_upload
from tests.conftest import RecordingQueue
from tests.helpers import NIT_PDF, TENDER_BODY, auth, make_department, make_user


@pytest.fixture
async def setup(api: httpx.AsyncClient, db_session: AsyncSession) -> dict[str, Any]:
    """Two departments, an officer and an evaluator in the first, an officer in the second,
    and one tender created by the first officer."""
    pwd = await make_department(db_session, "PWD_ELECTRICAL")
    other = await make_department(db_session, "WATER")
    await make_user(db_session, "officer@pwd.test", UserRole.TENDER_OFFICER, pwd)
    await make_user(db_session, "evaluator@pwd.test", UserRole.EVALUATOR, pwd)
    await make_user(db_session, "officer@water.test", UserRole.TENDER_OFFICER, other)

    officer = await auth(api, "officer@pwd.test")
    created = await api.post("/api/v1/tenders", json=TENDER_BODY, headers=officer)
    assert created.status_code == 201, created.text
    return {
        "tender": created.json(),
        "officer": officer,
        "evaluator": await auth(api, "evaluator@pwd.test"),
        "other_officer": await auth(api, "officer@water.test"),
    }


async def add_bid(api: httpx.AsyncClient, tender_id: str, headers: dict[str, str]) -> str:
    body = {"company": {"name": "Suryaprakash Electricals", "pan": "AAAPS1234A"}}
    response = await api.post(f"/api/v1/tenders/{tender_id}/bids", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def pdf_upload(name: str = "nit.pdf", data: bytes | None = None) -> dict[str, Any]:
    return {"file": (name, io.BytesIO(data or NIT_PDF.read_bytes()), "application/pdf")}


# --- tenders and who can see them --------------------------------------------------------


async def test_officer_creates_tender_in_own_department(
    setup: dict[str, Any], db_session: AsyncSession
) -> None:
    tender = setup["tender"]
    assert tender["work_category"] == "pwd_electrical"  # the pilot default
    assert tender["status"] == "draft"
    assert tender["estimated_cost"] == "13454500.00"  # money comes back exact, as text
    assert await db_session.scalar(select(AuditLog.id).where(AuditLog.action == "tender.created"))


async def test_other_department_cannot_see_the_tender(
    api: httpx.AsyncClient, setup: dict[str, Any]
) -> None:
    url = f"/api/v1/tenders/{setup['tender']['id']}"
    # 404, not 403: the other department isn't even told the tender exists
    assert (await api.get(url, headers=setup["other_officer"])).status_code == 404
    listed = await api.get("/api/v1/tenders", headers=setup["other_officer"])
    assert listed.json() == []


async def test_evaluator_can_read_but_not_create(
    api: httpx.AsyncClient, setup: dict[str, Any]
) -> None:
    listed = await api.get("/api/v1/tenders", headers=setup["evaluator"])
    assert [t["reference_no"] for t in listed.json()] == ["PWDE-2026-001"]
    body = {**TENDER_BODY, "reference_no": "PWDE-2026-002"}
    assert (
        await api.post("/api/v1/tenders", json=body, headers=setup["evaluator"])
    ).status_code == 403


async def test_duplicate_reference_is_refused(
    api: httpx.AsyncClient, setup: dict[str, Any]
) -> None:
    again = await api.post("/api/v1/tenders", json=TENDER_BODY, headers=setup["officer"])
    assert again.status_code == 409


# --- bids --------------------------------------------------------------------------------


async def test_company_is_reused_by_pan_and_bids_once(
    api: httpx.AsyncClient, setup: dict[str, Any], db_session: AsyncSession
) -> None:
    officer = setup["officer"]
    await add_bid(api, setup["tender"]["id"], officer)
    second_tender = await api.post(
        "/api/v1/tenders", json={**TENDER_BODY, "reference_no": "PWDE-2026-002"}, headers=officer
    )
    await add_bid(api, second_tender.json()["id"], officer)
    assert await db_session.scalar(select(func.count()).select_from(Company)) == 1

    body = {"company": {"name": "Suryaprakash Electricals", "pan": "AAAPS1234A"}}
    again = await api.post(
        f"/api/v1/tenders/{setup['tender']['id']}/bids", json=body, headers=officer
    )
    assert again.status_code == 409


# --- uploads -----------------------------------------------------------------------------


async def test_an_officer_deletes_a_bidder(
    api: httpx.AsyncClient,
    setup: dict[str, Any],
    db_session: AsyncSession,
    test_storage: Storage,
) -> None:
    officer, tender_id = setup["officer"], setup["tender"]["id"]
    bid_id = await add_bid(api, tender_id, officer)
    second = await api.post(
        f"/api/v1/tenders/{tender_id}/bids", json={"company": {"name": "Other"}}, headers=officer
    )
    other_id = second.json()["id"]
    url = f"/api/v1/tenders/{tender_id}/bids/{bid_id}"
    uploaded = await api.post(f"{url}/documents", files=pdf_upload(), headers=officer)
    assert uploaded.status_code == 201, uploaded.text
    key = await db_session.scalar(select(Document.storage_key).where(Document.bid_id == bid_id))
    assert key and test_storage.exists(key)

    assert (await api.delete(url, headers=setup["evaluator"])).status_code == 403
    assert (await api.delete(url, headers=setup["other_officer"])).status_code == 404

    tender = await db_session.get_one(Tender, uuid.UUID(tender_id))
    price = {"items": [{"sl": "1"}], "bids": {bid_id: {"total": "5"}, other_id: {"total": "6"}}}
    tender.details = {**tender.details, "price": {**price, "ranked": {"order": []}}}
    await db_session.commit()
    refused = await api.delete(url, headers=officer)
    assert refused.status_code == 409 and "re-open the prices" in refused.text
    assert test_storage.exists(key)

    tender.details = {**tender.details, "price": price}
    await db_session.commit()
    assert (await api.delete(url, headers=officer)).status_code == 204
    left = await api.get(f"/api/v1/tenders/{tender_id}/bids", headers=officer)
    assert [b["id"] for b in left.json()] == [other_id]
    await db_session.refresh(tender)
    assert tender.details["price"] == {"items": [{"sl": "1"}], "bids": {other_id: {"total": "6"}}}
    assert not test_storage.exists(key)
    firms = select(func.count()).select_from(Company).where(Company.pan == "AAAPS1234A")
    assert await db_session.scalar(firms) == 0
    entry = await db_session.scalar(select(AuditLog).where(AuditLog.action == "bid.deleted"))
    assert entry is not None and entry.before is not None
    assert entry.before["company"] == "Suryaprakash Electricals"
    assert [f["filename"] for f in entry.before["files"]] == ["nit.pdf"]
    assert (await api.delete(url, headers=officer)).status_code == 404

    # The last price goes: the next BOQ sets the items again
    gone = await api.delete(f"/api/v1/tenders/{tender_id}/bids/{other_id}", headers=officer)
    assert gone.status_code == 204
    await db_session.refresh(tender)
    assert tender.details["price"] == {"items": [], "bids": {}}


async def test_a_firm_that_bids_elsewhere_is_kept(
    api: httpx.AsyncClient, setup: dict[str, Any], db_session: AsyncSession
) -> None:
    officer = setup["officer"]
    body = {**TENDER_BODY, "reference_no": "ANOTHER-TENDER"}
    another = (await api.post("/api/v1/tenders", json=body, headers=officer)).json()["id"]
    first = await add_bid(api, setup["tender"]["id"], officer)
    kept = await add_bid(api, another, officer)
    url = f"/api/v1/tenders/{setup['tender']['id']}/bids/{first}"
    assert (await api.delete(url, headers=officer)).status_code == 204
    firms = select(Company.pan).join(Bid, Bid.company_id == Company.id)
    assert await db_session.scalar(firms.where(Bid.id == uuid.UUID(kept))) == "AAAPS1234A"


async def test_upload_stores_file_and_queues_inspection(
    api: httpx.AsyncClient,
    setup: dict[str, Any],
    db_session: AsyncSession,
    test_storage: Storage,
    queue: RecordingQueue,
) -> None:
    tender_id = setup["tender"]["id"]
    response = await api.post(
        f"/api/v1/tenders/{tender_id}/documents",
        files=pdf_upload("../../NIT final.pdf"),
        data={"doc_type": "nit"},
        headers=setup["officer"],
    )
    assert response.status_code == 201, response.text
    body = response.json()
    document = body["document"]
    assert document["original_filename"] == "NIT final.pdf"  # folder part removed
    assert document["content_type"] == "application/pdf"
    assert document["sha256"] == hashlib.sha256(NIT_PDF.read_bytes()).hexdigest()
    assert document["status"] == "uploaded"

    # the bytes really are in storage, under our own key (not the uploader's file name)
    row = await db_session.get(Document, document["id"])
    assert row is not None
    assert row.storage_key.startswith(f"tenders/{tender_id}/tender/")
    assert test_storage.read(row.storage_key) == NIT_PDF.read_bytes()

    # a background job was saved and handed to the queue
    job = await db_session.get(Job, body["job_id"])
    assert job is not None and job.kind == "document.inspect"
    assert [str(j) for j in queue.job_ids] == [body["job_id"]]


async def test_renamed_non_pdf_is_rejected(
    api: httpx.AsyncClient, setup: dict[str, Any], db_session: AsyncSession, queue: RecordingQueue
) -> None:
    fake = b"MZ\x90\x00 this is a Windows program, not a PDF"
    response = await api.post(
        f"/api/v1/tenders/{setup['tender']['id']}/documents",
        files=pdf_upload("licence.pdf", fake),
        headers=setup["officer"],
    )
    assert response.status_code == 422
    assert await db_session.scalar(select(func.count()).select_from(Document)) == 0
    assert queue.job_ids == []


async def test_bid_document_must_belong_to_that_tender(
    api: httpx.AsyncClient, setup: dict[str, Any]
) -> None:
    officer = setup["officer"]
    bid_id = await add_bid(api, setup["tender"]["id"], officer)
    other = await api.post(
        "/api/v1/tenders", json={**TENDER_BODY, "reference_no": "PWDE-2026-009"}, headers=officer
    )
    # right bid id, wrong tender in the URL
    response = await api.post(
        f"/api/v1/tenders/{other.json()['id']}/bids/{bid_id}/documents",
        files=pdf_upload(),
        headers=officer,
    )
    assert response.status_code == 404


async def test_download_returns_the_file_and_is_audited(
    api: httpx.AsyncClient, setup: dict[str, Any], db_session: AsyncSession
) -> None:
    bid_id = await add_bid(api, setup["tender"]["id"], setup["officer"])
    uploaded = await api.post(
        f"/api/v1/tenders/{setup['tender']['id']}/bids/{bid_id}/documents",
        files=pdf_upload("licence.pdf"),
        data={"doc_type": "electrical_contractor_licence"},
        headers=setup["officer"],
    )
    document_id = uploaded.json()["document"]["id"]

    download = await api.get(
        f"/api/v1/documents/{document_id}/download", headers=setup["evaluator"]
    )
    assert download.status_code == 200
    assert download.content == NIT_PDF.read_bytes()
    assert "licence.pdf" in download.headers["content-disposition"]
    assert await db_session.scalar(
        select(AuditLog.id).where(AuditLog.action == "document.downloaded")
    )

    blocked = await api.get(
        f"/api/v1/documents/{document_id}/download", headers=setup["other_officer"]
    )
    assert blocked.status_code == 404


# --- the checks on their own (no API needed) ---------------------------------------------


def test_check_upload_detects_type_size_and_fingerprint() -> None:
    data = NIT_PDF.read_bytes()
    checked = check_upload(io.BytesIO(data), "nit.pdf", max_bytes=len(data))
    assert checked.kind is PDF
    assert checked.size_bytes == len(data)
    assert checked.sha256 == hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize(
    ("data", "message"),
    [(b"", "empty"), (b"%PDF-" + b"x" * 100, "larger than"), (b"hello", "Only PDF")],
)
def test_check_upload_rejects(data: bytes, message: str) -> None:
    with pytest.raises(UploadRejected, match=message):
        check_upload(io.BytesIO(data), "file.pdf", max_bytes=50)


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("licence.pdf", "licence.pdf"),
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\me\\GST cert.pdf", "GST cert.pdf"),
        ("<script>.pdf", "_script_.pdf"),
        (None, "upload"),
    ],
)
def test_clean_filename(raw: str | None, clean: str) -> None:
    assert clean_filename(raw) == clean


async def test_the_same_file_is_not_taken_twice(
    api: httpx.AsyncClient,
    setup: dict[str, Any],
    db_session: AsyncSession,
    test_storage: Storage,
    queue: RecordingQueue,
) -> None:
    path = f"/api/v1/tenders/{setup['tender']['id']}/documents"

    async def send(doc_type: str = "nit") -> httpx.Response:
        files, data = pdf_upload("NIT.pdf"), {"doc_type": doc_type}
        return await api.post(path, files=files, data=data, headers=setup["officer"])

    first = await send()
    assert first.status_code == 201
    again = await send()
    assert again.status_code == 409 and "NIT.pdf" in again.json()["detail"]
    assert (await send("corrigendum")).status_code == 201  # the same file for another purpose

    document = await db_session.get(Document, uuid.UUID(first.json()["document"]["id"]))
    assert document is not None
    document.quality = {**document.quality, "ai_status": "failed"}  # sent again to retry it
    await db_session.commit()
    assert (await send()).status_code == 201
