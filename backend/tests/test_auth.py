"""Login, tokens, roles and the audit trail they leave."""

from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models import AuditLog, Department, User, UserRole
from app.modules.identity.security import create_access_token, hash_password

PASSWORD = "correct-horse-battery"


async def make_user(
    session: AsyncSession, email: str, role: UserRole = UserRole.EVALUATOR, active: bool = True
) -> User:
    user = User(
        email=email,
        full_name="Test User",
        role=role,
        password_hash=hash_password(PASSWORD),
        is_active=active,
    )
    session.add(user)
    await session.flush()
    return user


async def login(api: httpx.AsyncClient, email: str, password: str = PASSWORD) -> httpx.Response:
    # OAuth2 login is a form post, not JSON
    return await api.post("/api/v1/auth/login", data={"username": email, "password": password})


async def token_for(api: httpx.AsyncClient, email: str) -> dict[str, str]:
    response = await login(api, email)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def audit_actions(session: AsyncSession) -> list[str]:
    return list(await session.scalars(select(AuditLog.action).order_by(AuditLog.created_at)))


# --- passwords ---------------------------------------------------------------------------


async def test_password_is_stored_only_as_a_hash(db_session: AsyncSession) -> None:
    user = await make_user(db_session, "officer@pwd.test")
    assert user.password_hash is not None
    assert PASSWORD not in user.password_hash
    assert user.password_hash.startswith("$argon2")


# --- login -------------------------------------------------------------------------------


async def test_login_returns_a_token_that_works(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, "officer@pwd.test")
    headers = await token_for(api, "OFFICER@pwd.test ")  # case and spaces don't matter

    me = await api.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "officer@pwd.test"
    assert "password_hash" not in me.json()
    assert await audit_actions(db_session) == ["auth.login"]


async def test_me_names_the_users_own_office(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    office = Department(code="PWD_PUNE", name="PWD Pune", name_mr="सा. बां. पुणे")
    db_session.add(office)
    user = await make_user(db_session, "officer@pwd.test")
    headers = await token_for(api, "officer@pwd.test")
    assert (await api.get("/api/v1/auth/me", headers=headers)).json()["department_name"] is None
    await db_session.flush()
    user.department_id = office.id
    await db_session.flush()
    me = (await api.get("/api/v1/auth/me", headers=headers)).json()
    assert (me["department_name"], me["department_name_mr"]) == ("PWD Pune", "सा. बां. पुणे")


@pytest.mark.parametrize("case", ["wrong_password", "unknown_email", "inactive_user"])
async def test_failed_logins_look_the_same_and_are_audited(
    api: httpx.AsyncClient, db_session: AsyncSession, case: str
) -> None:
    await make_user(db_session, "officer@pwd.test", active=case != "inactive_user")
    email = "nobody@pwd.test" if case == "unknown_email" else "officer@pwd.test"
    password = "wrong-password" if case == "wrong_password" else PASSWORD

    response = await login(api, email, password)
    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"  # never says which
    assert await audit_actions(db_session) == ["auth.login_failed"]


# --- tokens ------------------------------------------------------------------------------


async def test_requests_without_a_token_are_rejected(api: httpx.AsyncClient) -> None:
    assert (await api.get("/api/v1/auth/me")).status_code == 401


async def test_expired_token_is_rejected(api: httpx.AsyncClient, db_session: AsyncSession) -> None:
    user = await make_user(db_session, "officer@pwd.test")
    old = create_access_token(user.id, user.role, now=datetime.now(UTC) - timedelta(hours=2))
    response = await api.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old}"})
    assert response.status_code == 401


async def test_forged_token_is_rejected(api: httpx.AsyncClient, db_session: AsyncSession) -> None:
    user = await make_user(db_session, "officer@pwd.test")
    forged = jwt.encode(
        {
            "sub": str(user.id),
            "role": "admin",
            "typ": "access",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(hours=1),
        },
        "a-key-an-attacker-guessed-that-is-not-our-secret",
        algorithm="HS256",
    )
    response = await api.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


async def test_deactivated_user_loses_access_immediately(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session, "officer@pwd.test")
    headers = await token_for(api, "officer@pwd.test")
    user.is_active = False
    await db_session.flush()
    assert (await api.get("/api/v1/auth/me", headers=headers)).status_code == 401


# --- roles -------------------------------------------------------------------------------


async def test_only_admins_can_manage_users(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, "evaluator@pwd.test", role=UserRole.EVALUATOR)
    headers = await token_for(api, "evaluator@pwd.test")
    assert (await api.get("/api/v1/users", headers=headers)).status_code == 403


async def test_admin_creates_user_and_it_is_audited(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, "admin@pwd.test", role=UserRole.ADMIN)
    headers = await token_for(api, "admin@pwd.test")

    body = {
        "email": "New.Officer@pwd.test",
        "full_name": "New Officer",
        "role": "tender_officer",
        "password": "a-long-enough-password",
    }
    created = await api.post("/api/v1/users", json=body, headers=headers)
    assert created.status_code == 201, created.text
    assert created.json()["email"] == "new.officer@pwd.test"  # normalised

    again = await api.post("/api/v1/users", json=body, headers=headers)
    assert again.status_code == 409

    entry = await db_session.scalar(select(AuditLog).where(AuditLog.action == "user.created"))
    assert entry is not None
    assert entry.after is not None
    assert entry.after["role"] == "tender_officer"
    assert "password" not in str(entry.after)  # secrets never reach the audit log
    assert entry.request_id  # links back to the API log line


async def test_short_passwords_are_refused(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, "admin@pwd.test", role=UserRole.ADMIN)
    headers = await token_for(api, "admin@pwd.test")
    body = {"email": "x@pwd.test", "full_name": "X Y", "role": "evaluator", "password": "short"}
    assert (await api.post("/api/v1/users", json=body, headers=headers)).status_code == 422


async def test_update_records_before_and_after(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, "admin@pwd.test", role=UserRole.ADMIN)
    target = await make_user(db_session, "evaluator@pwd.test")
    headers = await token_for(api, "admin@pwd.test")

    response = await api.patch(
        f"/api/v1/users/{target.id}", json={"is_active": False}, headers=headers
    )
    assert response.status_code == 200
    entry = await db_session.scalar(select(AuditLog).where(AuditLog.action == "user.updated"))
    assert entry is not None and entry.before and entry.after
    assert (entry.before["is_active"], entry.after["is_active"]) == (True, False)


async def test_admin_cannot_lock_themselves_out(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    admin = await make_user(db_session, "admin@pwd.test", role=UserRole.ADMIN)
    headers = await token_for(api, "admin@pwd.test")
    response = await api.patch(
        f"/api/v1/users/{admin.id}", json={"role": "evaluator"}, headers=headers
    )
    assert response.status_code == 400


# --- settings ----------------------------------------------------------------------------


def test_production_refuses_a_weak_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(_env_file=None, environment="production")  # type: ignore[call-arg]
