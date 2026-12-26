"""Bad input found by trying to break the app: it must be refused, never crash (500)."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
from botocore.exceptions import EndpointConnectionError
from fastapi import FastAPI
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import DataError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import add_error_handlers
from app.models import AuditLog, UserRole
from app.modules.bids.schemas import BidCreate, CompanyIn
from app.modules.checklists.schemas import ConfirmChecklist
from app.modules.documents.fact_schemas import ReviewedFacts
from app.modules.documents.schemas import DocumentPart, DocumentParts
from app.modules.drafting.documents.template import load_tender_template
from app.modules.evaluation.schemas import ConfirmAndVerify
from app.modules.identity.auth_router import MAX_WRONG_PASSWORDS
from app.modules.shortfalls.schemas import ShortfallCreate
from app.modules.tenders.schemas import TenderCreate
from tests.test_auth import login, make_user, token_for

TENDER: dict[str, Any] = {
    "reference_no": "NIT/1",
    "title": "Road work",
    "estimated_cost": "1000",
}


# --- login -------------------------------------------------------------------------------


def _failures(email: str, count: int, minutes_ago: float) -> list[AuditLog]:
    at = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    return [
        AuditLog(
            action="auth.login_failed", entity_type="user", after={"email": email}, created_at=at
        )
        for _ in range(count)
    ]


@pytest.mark.parametrize("known", [True, False])
async def test_too_many_wrong_passwords_must_wait(
    api: httpx.AsyncClient, db_session: AsyncSession, known: bool
) -> None:
    if known:
        await make_user(db_session, "officer@pwd.test")
    await make_user(db_session, "other@pwd.test")
    for _ in range(MAX_WRONG_PASSWORDS):
        assert (await login(api, "officer@pwd.test", "wrong")).status_code == 401
    # Even the right password waits; the answer is the same for an email that doesn't exist
    blocked = await login(api, "Officer@pwd.test ")
    assert blocked.status_code == 429
    assert 0 < int(blocked.headers["Retry-After"]) <= 15 * 60
    assert (await login(api, "other@pwd.test")).status_code == 200  # nobody else is affected
    failed = select(func.count()).where(AuditLog.action == "auth.login_failed")
    assert await db_session.scalar(failed) == MAX_WRONG_PASSWORDS  # refused tries don't extend it


async def test_the_wait_ends(api: httpx.AsyncClient, db_session: AsyncSession) -> None:
    await make_user(db_session, "officer@pwd.test")
    db_session.add_all(_failures("officer@pwd.test", MAX_WRONG_PASSWORDS, minutes_ago=16))
    await db_session.flush()
    assert (await login(api, "officer@pwd.test")).status_code == 200


async def test_a_good_login_clears_earlier_slips(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, "officer@pwd.test")
    db_session.add_all(_failures("officer@pwd.test", MAX_WRONG_PASSWORDS - 1, minutes_ago=5))
    await db_session.flush()
    assert (await login(api, "officer@pwd.test")).status_code == 200
    assert (await login(api, "officer@pwd.test", "wrong")).status_code == 401
    assert (await login(api, "officer@pwd.test")).status_code == 200


async def test_login_with_a_nul_character(api: httpx.AsyncClient, db_session: AsyncSession) -> None:
    assert (await login(api, "a\x00b@pwd.test", "x\x00y")).status_code == 401


# --- users -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        {"full_name": None},
        {"role": None},
        {"is_active": None},
        {"full_name": "   "},
        {"full_name": "A\x00B"},
        {"company_id": str(uuid.uuid4())},
    ],
)
async def test_bad_user_changes_are_refused(
    api: httpx.AsyncClient, db_session: AsyncSession, body: dict[str, Any]
) -> None:
    admin = await make_user(db_session, "admin@pwd.test", role=UserRole.ADMIN)
    headers = await token_for(api, "admin@pwd.test")
    answer = await api.patch(f"/api/v1/users/{admin.id}", json=body, headers=headers)
    assert answer.status_code == 422, answer.text


async def test_a_company_link_can_be_removed(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    admin = await make_user(db_session, "admin@pwd.test", role=UserRole.ADMIN)
    headers = await token_for(api, "admin@pwd.test")
    answer = await api.patch(
        f"/api/v1/users/{admin.id}", json={"company_id": None}, headers=headers
    )
    assert answer.status_code == 200


# --- tenders and bids --------------------------------------------------------------------


def test_spaces_and_line_breaks_are_tidied() -> None:
    tender = TenderCreate(**{**TENDER, "reference_no": "  NIT \n 1 ", "title": " Road\t work\r\n"})
    assert (tender.reference_no, tender.title) == ("NIT 1", "Road work")
    assert CompanyIn(name="  शिव   कन्स्ट्रक्शन ").name == "शिव कन्स्ट्रक्शन"


@pytest.mark.parametrize(
    "change",
    [
        {"title": "    "},
        {"reference_no": "    "},
        {"title": "Road\x00work"},
        {"title": None},
        {"emd_amount": "1000.01"},  # more than the whole work
        {"bid_submission_end": "0001-01-01T00:00:00Z"},
        {"bid_submission_end": "9999-01-01T00:00:00Z"},
    ],
)
def test_impossible_tenders_are_refused(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        TenderCreate(**{**TENDER, **change})


@pytest.mark.parametrize(
    "change",
    [{"emd_amount": "0"}, {"emd_amount": "1000"}, {"bid_submission_end": "2004-02-29T17:30:00"}],
)
def test_unusual_but_possible_tenders_are_accepted(change: dict[str, Any]) -> None:
    TenderCreate(**{**TENDER, **change})


def test_company_numbers_must_agree() -> None:
    CompanyIn(name="Shiv", pan="ABCDE1234F", gstin="27ABCDE1234F1Z5")
    CompanyIn(name="Shiv", gstin="27ABCDE1234F1Z5")  # a PAN is not always known
    with pytest.raises(ValidationError, match="another PAN"):
        CompanyIn(name="Shiv", pan="ABCDE1234F", gstin="27ZZZZZ1234F1Z5")
    with pytest.raises(ValidationError):
        CompanyIn(name="   ")
    with pytest.raises(ValidationError):
        BidCreate(company=CompanyIn(name="Shiv"), submitted_at=datetime(1, 1, 1))


def test_a_long_bid_can_have_many_documents() -> None:
    part = DocumentPart(doc_type="technical_other", page_from=1, page_to=1)
    assert len(DocumentParts(parts=[part] * 324).parts) == 324


# --- problems outside the request's own code -----------------------------------------------


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (DataError("select", {}, Exception("invalid byte sequence")), 422),
        (OperationalError("select", {}, Exception("gone")), 503),
        (EndpointConnectionError(endpoint_url="http://storage"), 503),
    ],
)
async def test_storage_and_database_problems_are_explained(error: Exception, code: int) -> None:
    app = FastAPI()
    add_error_handlers(app)

    @app.get("/")
    async def broken() -> None:
        raise error

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        answer = await client.get("/")
    assert answer.status_code == code
    assert "select" not in answer.text and "http://storage" not in answer.text


@pytest.mark.parametrize("request_id", ["x" * 200, "a b", "a;DROP"])
async def test_a_strange_request_id_is_replaced(
    api: httpx.AsyncClient, db_session: AsyncSession, request_id: str
) -> None:
    answer = await api.post(
        "/api/v1/auth/login",
        data={"username": "nobody@pwd.test", "password": "x"},
        headers={"X-Request-ID": request_id},
    )
    assert answer.status_code == 401
    assert len(answer.headers["X-Request-ID"]) == 32


@pytest.mark.parametrize("key", ["x" * 6000, "../secrets", "a/b", "", "a\x00"])
def test_a_template_name_is_never_a_path(key: str) -> None:
    assert load_tender_template(key) is None


@pytest.mark.parametrize("closing", ["0001-01-01T00:00:00Z", "9999-12-31T23:59:59Z"])
def test_impossible_closing_dates_are_refused_everywhere(closing: str) -> None:
    item = {"id": str(uuid.uuid4())}
    with pytest.raises(ValidationError):
        ConfirmAndVerify.model_validate({"bid_submission_end": closing, "items": [item]})
    with pytest.raises(ValidationError):
        ConfirmChecklist.model_validate({"bid_submission_end": closing})
    with pytest.raises(ValidationError):
        ReviewedFacts.model_validate({"paid_at": closing})


@pytest.mark.parametrize("days", [-1, 400, -20000])
def test_a_reply_date_the_bidder_cannot_meet_is_refused(days: int) -> None:
    day = date.today() + timedelta(days=days - 1 if days < 0 else days)
    body = {"missing": [{"name": "GST certificate"}], "reply_by": day.isoformat()}
    with pytest.raises(ValidationError):
        ShortfallCreate.model_validate(body)
    body["reply_by"] = (date.today() + timedelta(days=7)).isoformat()
    assert ShortfallCreate.model_validate(body).reply_by
