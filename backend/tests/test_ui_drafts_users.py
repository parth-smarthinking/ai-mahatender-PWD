"""What the pages "Create tender with AI" and "Users" ask for besides their main data."""

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.ai.llm import FakeLLM
from app.models import UserRole
from tests.conftest import AIBox
from tests.helpers import auth, make_department, make_user

DRAFTS = "/api/v1/tender-drafts"
OFFICES = "/api/v1/users/departments"


async def test_the_page_knows_whether_the_ai_is_on(
    api: httpx.AsyncClient, db_session: AsyncSession, ai: AIBox
) -> None:
    office = await make_department(db_session, "SMB1")
    await make_user(db_session, "officer@pwd.test", UserRole.TENDER_OFFICER, department=office)
    await make_user(db_session, "evaluator@pwd.test", UserRole.EVALUATOR, department=office)
    officer = await auth(api, "officer@pwd.test")

    ai.client = None
    assert (await api.get(f"{DRAFTS}/ai", headers=officer)).json() == {"ai_on": False}
    ai.client = FakeLLM()
    assert (await api.get(f"{DRAFTS}/ai", headers=officer)).json() == {"ai_on": True}

    evaluator = await auth(api, "evaluator@pwd.test")
    assert (await api.get(f"{DRAFTS}/ai", headers=evaluator)).status_code == 403


async def test_the_history_names_the_person(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    office = await make_department(db_session, "SMB1")
    user = await make_user(
        db_session, "officer@pwd.test", UserRole.TENDER_OFFICER, department=office
    )
    officer = await auth(api, "officer@pwd.test")
    draft = await api.post(DRAFTS, headers=officer, json={"template_key": "dhule_b1_v1"})
    assert draft.status_code == 201, draft.text

    history = (await api.get(f"{DRAFTS}/{draft.json()['id']}/history", headers=officer)).json()
    assert [(h["by"], h["by_name"]) for h in history] == [("officer@pwd.test", user.full_name)]


async def test_only_an_admin_sees_the_offices(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    first = await make_department(db_session, "SMB1")
    second = await make_department(db_session, "KOL")
    await make_user(db_session, "admin@pwd.test", UserRole.ADMIN)
    await make_user(db_session, "officer@pwd.test", UserRole.TENDER_OFFICER, department=first)

    offices = (await api.get(OFFICES, headers=await auth(api, "admin@pwd.test"))).json()
    assert {o["id"] for o in offices} == {str(first.id), str(second.id)}
    assert set(offices[0]) == {"id", "name", "name_mr"}

    refused = await api.get(OFFICES, headers=await auth(api, "officer@pwd.test"))
    assert refused.status_code == 403
