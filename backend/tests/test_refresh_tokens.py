"""Staying signed in: renewing the access token, and everything that ends a sign-in."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.models import AuditLog, RefreshToken, User, UserRole
from app.modules.identity import sessions
from app.modules.identity.security import hash_password
from tests.test_auth import PASSWORD, audit_actions, login, make_user

EMAIL = "officer@pwd.test"


async def sign_in(api: httpx.AsyncClient, email: str = EMAIL, remember: bool = False) -> Any:
    form = {"username": email, "password": PASSWORD, "remember": str(remember).lower()}
    response = await api.post("/api/v1/auth/login", data=form)
    assert response.status_code == 200, response.text
    return response.json()


async def renew(api: httpx.AsyncClient, token: str) -> httpx.Response:
    return await api.post("/api/v1/auth/refresh", json={"refresh_token": token})


async def me(api: httpx.AsyncClient, token: str) -> int:
    headers = {"Authorization": f"Bearer {token}"}
    return (await api.get("/api/v1/auth/me", headers=headers)).status_code


async def used_long_ago(session: AsyncSession) -> None:
    earlier = datetime.now(UTC) - sessions.REUSE_GRACE - timedelta(seconds=1)
    await session.execute(
        update(RefreshToken).where(RefreshToken.used_at.is_not(None)).values(used_at=earlier)
    )


async def test_a_refresh_token_gives_a_new_pair(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, EMAIL)
    first = await sign_in(api)
    response = await renew(api, first["refresh_token"])
    assert response.status_code == 200, response.text
    second = response.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert second["expires_in"] == get_settings().access_token_minutes * 60
    assert await me(api, second["access_token"]) == 200
    # and so on, for as long as the sign-in lasts
    assert (await renew(api, second["refresh_token"])).status_code == 200
    assert await audit_actions(db_session) == ["auth.login"]  # renewing is not a new sign-in


async def test_only_hashes_are_stored(api: httpx.AsyncClient, db_session: AsyncSession) -> None:
    await make_user(db_session, EMAIL)
    token = (await sign_in(api))["refresh_token"]
    row = (await db_session.scalars(select(RefreshToken))).one()
    assert token not in {str(getattr(row, c.key)) for c in RefreshToken.__table__.columns}


@pytest.mark.parametrize(
    ("remember", "lasts"), [(False, timedelta(hours=12)), (True, timedelta(days=7))]
)
async def test_a_sign_in_ends_at_the_time_set_at_login(
    api: httpx.AsyncClient, db_session: AsyncSession, remember: bool, lasts: timedelta
) -> None:
    await make_user(db_session, EMAIL)
    tokens = await sign_in(api, remember=remember)
    assert tokens["remember"] is remember
    assert lasts.total_seconds() - 60 < tokens["refresh_expires_in"] <= lasts.total_seconds()

    # An hour later: renewing does not make it longer
    await db_session.execute(
        update(RefreshToken).values(expires_at=RefreshToken.expires_at - timedelta(hours=1))
    )
    later = (await renew(api, tokens["refresh_token"])).json()
    assert later["remember"] is remember
    assert later["refresh_expires_in"] <= lasts.total_seconds() - 3600

    await db_session.execute(update(RefreshToken).values(expires_at=datetime.now(UTC)))
    assert (await renew(api, later["refresh_token"])).status_code == 401


async def test_a_used_token_that_comes_back_ends_the_whole_sign_in(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, EMAIL)
    stolen = (await sign_in(api))["refresh_token"]
    other_computer = (await sign_in(api))["refresh_token"]
    current = (await renew(api, stolen)).json()
    await used_long_ago(db_session)

    assert (await renew(api, stolen)).status_code == 401
    assert (await renew(api, current["refresh_token"])).status_code == 401  # thief's or officer's
    assert await me(api, current["access_token"]) == 401
    assert (await renew(api, other_computer)).status_code == 200  # another sign-in goes on
    actions = await audit_actions(db_session)
    assert actions.count("auth.refresh_token_reused") == 1


async def test_two_requests_with_the_same_token_both_go_on(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, EMAIL)
    token = (await sign_in(api))["refresh_token"]
    one, two = (await renew(api, token)).json(), (await renew(api, token)).json()
    assert one["refresh_token"] != two["refresh_token"]
    await used_long_ago(db_session)
    # The browser keeps the one that arrives last; it may be either, and much later
    assert (await renew(api, two["refresh_token"])).status_code == 200
    assert (await renew(api, one["refresh_token"])).status_code == 200


async def test_two_refreshes_at_the_same_moment(test_database_url: str) -> None:
    """On two real connections, which wait for each other."""
    engine = create_async_engine(test_database_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user = User(
        id=uuid.uuid4(), email="twice@pwd.test", full_name="Two Tabs", role=UserRole.EVALUATOR,
        password_hash=hash_password(PASSWORD),
    )  # fmt: skip
    try:
        async with factory() as session:
            session.add(user)
            await session.flush()
            ends = datetime.now(UTC) + timedelta(hours=1)
            token = sessions._issue(session, user, uuid.uuid4(), ends, False).refresh_token
            await session.commit()

        async def once() -> str:
            async with factory() as session:
                return (await sessions.refresh(session, token)).refresh_token

        new = await asyncio.gather(*(once() for _ in range(4)))
        assert len({token, *new}) == 5
        async with factory() as session:
            mine = select(func.count()).where(RefreshToken.user_id == user.id)
            assert await session.scalar(mine) == 5
            assert await session.scalar(mine.where(RefreshToken.revoked_at.is_not(None))) == 0
    finally:
        async with factory() as session:
            await session.execute(delete(User).where(User.id == user.id))
            await session.commit()
        await engine.dispose()


async def test_unknown_tokens_are_refused(api: httpx.AsyncClient, db_session: AsyncSession) -> None:
    await make_user(db_session, EMAIL)
    access = (await sign_in(api))["access_token"]
    for token in ("made-up", access, "\x00"):
        assert (await renew(api, token)).status_code == 401
    assert (await renew(api, "")).status_code == 422


async def test_an_inactive_user_gets_no_new_token(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session, EMAIL)
    token = (await sign_in(api))["refresh_token"]
    user.is_active = False
    assert (await renew(api, token)).status_code == 401
    user.is_active = True  # what ended stays ended
    assert (await renew(api, token)).status_code == 401


async def test_deactivating_a_user_ends_their_sign_ins(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session, EMAIL)
    await make_user(db_session, "admin@pwd.test", role=UserRole.ADMIN)
    token = (await sign_in(api))["refresh_token"]
    admin = await sign_in(api, "admin@pwd.test")
    headers = {"Authorization": f"Bearer {admin['access_token']}"}
    for active in (False, True):
        response = await api.patch(
            f"/api/v1/users/{user.id}", json={"is_active": active}, headers=headers
        )
        assert response.status_code == 200, response.text
    assert (await renew(api, token)).status_code == 401
    assert (await renew(api, admin["refresh_token"])).status_code == 200


async def test_another_password_ends_the_sign_ins(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    user = await make_user(db_session, EMAIL)
    token = (await sign_in(api))["refresh_token"]
    user.password_hash = hash_password("a-new-long-password")
    assert (await renew(api, token)).status_code == 401
    rows = await db_session.scalars(select(RefreshToken.revoked_at))
    assert all(rows)


async def test_logout_ends_this_sign_in_only(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, EMAIL)
    first = await sign_in(api)
    here = (await renew(api, first["refresh_token"])).json()["refresh_token"]
    elsewhere = await sign_in(api)
    for _ in range(2):  # twice does no harm, and is written down once
        response = await api.post("/api/v1/auth/logout", json={"refresh_token": here})
        assert response.status_code == 204
    assert (await renew(api, here)).status_code == 401
    assert await me(api, first["access_token"]) == 401  # at once, not when it runs out
    assert await me(api, elsewhere["access_token"]) == 200
    assert (await renew(api, elsewhere["refresh_token"])).status_code == 200
    assert (await audit_actions(db_session)).count("auth.logout") == 1
    entry = await db_session.scalar(select(AuditLog).where(AuditLog.action == "auth.logout"))
    assert entry is not None and entry.actor_user_id == entry.entity_id
    unknown = await api.post("/api/v1/auth/logout", json={"refresh_token": "made-up"})
    assert unknown.status_code == 204


async def test_ended_sign_ins_are_tidied_up_at_the_next_login(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    await make_user(db_session, EMAIL)
    await sign_in(api)
    past = datetime.now(UTC) - timedelta(days=1)
    await db_session.execute(update(RefreshToken).values(expires_at=past))
    assert (await login(api, EMAIL)).status_code == 200
    assert await db_session.scalar(select(func.count()).select_from(RefreshToken)) == 1
