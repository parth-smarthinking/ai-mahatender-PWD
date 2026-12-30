"""Staying signed in: a short access token, renewed with a refresh token.

Every request carries the access token, which works for some minutes, or until its sign-in is
revoked. The refresh token gets the next one. It works once: each renewal also gives a new refresh
token. So a stolen one shows: the thief and the officer both present the same token, and the
one who comes second ends the whole sign-in.

Two requests of one browser may renew at the same moment (tabs, parallel requests). Within
`REUSE_GRACE` of its first use a token is therefore accepted again, and each gets its own new
token. Both work, whichever the browser keeps.

A renewal never makes a sign-in longer: it ends at the time that was set at login.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.problems import Unauthorized
from app.models import RefreshToken, User
from app.modules.identity.schemas import Token
from app.modules.identity.security import create_access_token
from app.services.audit import record_audit

REUSE_GRACE = timedelta(seconds=60)


def _hash(value: str) -> str:
    # Plain SHA-256 is enough: a refresh token is 256 random bits, nothing to guess
    return hashlib.sha256(value.encode()).hexdigest()


def _password_mark(user: User) -> str:
    return _hash(user.password_hash or "")


async def _lock(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    """One change to a user's sign-ins at a time, so none slips past a revocation."""
    return await session.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update(key_share=True)  # does not hold up rows that only refer to the user
        .execution_options(populate_existing=True)
    )


def _issue(
    session: AsyncSession, user: User, sign_in_id: uuid.UUID, expires_at: datetime, remember: bool
) -> Token:
    token = secrets.token_urlsafe(32)
    session.add(
        RefreshToken(
            user_id=user.id,
            sign_in_id=sign_in_id,
            token_hash=_hash(token),
            password_mark=_password_mark(user),
            remember=remember,
            expires_at=expires_at,
        )
    )
    return Token(
        access_token=create_access_token(user.id, user.role, sign_in_id=sign_in_id),
        expires_in=get_settings().access_token_minutes * 60,
        refresh_token=token,
        refresh_expires_in=int((expires_at - datetime.now(UTC)).total_seconds()),
        remember=remember,
    )


async def _revoke(session: AsyncSession, sign_in_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.sign_in_id == sign_in_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


async def is_revoked(session: AsyncSession, sign_in_id: uuid.UUID) -> bool:
    """Signed out, or ended for another reason than its time (then the access token ends too)."""
    revoked = select(RefreshToken.id).where(
        RefreshToken.sign_in_id == sign_in_id, RefreshToken.revoked_at.is_not(None)
    )
    return await session.scalar(revoked.limit(1)) is not None


async def start(session: AsyncSession, user: User, remember: bool) -> Token:
    """A new sign-in, after the password was checked. Commits."""
    settings = get_settings()
    now = datetime.now(UTC)
    # Tidy up: this user's sign-ins that ended by themselves
    await session.execute(
        delete(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.expires_at < now)
    )
    lasts = (
        timedelta(days=settings.refresh_token_remember_days)
        if remember
        else timedelta(hours=settings.refresh_token_hours)
    )
    record_audit(session, action="auth.login", entity_type="user", entity_id=user.id, actor=user)
    tokens = _issue(session, user, uuid.uuid4(), now + lasts, remember)
    await session.commit()
    return tokens


async def refresh(session: AsyncSession, token: str) -> Token:
    """The next access and refresh token. Commits, also when it refuses."""
    over = Unauthorized("The sign-in has ended. Sign in again.")  # never says why
    row = await session.scalar(select(RefreshToken).where(RefreshToken.token_hash == _hash(token)))
    user = await _lock(session, row.user_id) if row else None
    if row is None or user is None:
        raise over
    await session.refresh(row)  # another request may have used it while we waited
    now = datetime.now(UTC)
    if row.revoked_at or row.expires_at <= now:
        raise over

    reused = row.used_at is not None and now - row.used_at > REUSE_GRACE
    if reused or not user.is_active or row.password_mark != _password_mark(user):
        await _revoke(session, row.sign_in_id)
        if reused:
            record_audit(
                session,
                action="auth.refresh_token_reused",
                entity_type="user",
                entity_id=user.id,
                after={"sign_in_id": str(row.sign_in_id)},
            )
        await session.commit()
        raise over

    row.used_at = row.used_at or now
    tokens = _issue(session, user, row.sign_in_id, row.expires_at, row.remember)
    await session.commit()
    return tokens


async def end(session: AsyncSession, token: str) -> None:
    """Sign out: ends the sign-in this token belongs to. An unknown token is no error."""
    row = await session.scalar(select(RefreshToken).where(RefreshToken.token_hash == _hash(token)))
    user = await _lock(session, row.user_id) if row else None
    if row is None or user is None:
        return
    await session.refresh(row)
    if row.revoked_at is None:
        await _revoke(session, row.sign_in_id)
        record_audit(
            session, action="auth.logout", entity_type="user", entity_id=user.id, actor=user
        )
        await session.commit()


async def end_all(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Ends every sign-in of a user. The caller commits it with the change that is the reason."""
    await _lock(session, user_id)
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
