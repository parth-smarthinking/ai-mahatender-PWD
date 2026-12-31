"""Login, staying signed in, and "who am I".

POST /api/v1/auth/login    email + password (form fields `username`, `password`, `remember`)
                           -> tokens; 429 for a while after too many wrong passwords for one email
POST /api/v1/auth/refresh  refresh token -> new tokens; 401 when the sign-in is over
POST /api/v1/auth/logout   ends the sign-in of this refresh token
GET  /api/v1/auth/me       the logged-in user
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionDep
from app.models import AuditLog, Department, User
from app.modules.identity import sessions
from app.modules.identity.dependencies import CurrentUser
from app.modules.identity.schemas import MeRead, RefreshTokenIn, Token
from app.modules.identity.security import verify_password
from app.services.audit import record_audit

router = APIRouter(prefix="/auth", tags=["auth"])

MAX_WRONG_PASSWORDS = 10  # for one email, within WINDOW and since its last good login
WINDOW = timedelta(minutes=15)


async def _wait_before_retry(session: AsyncSession, email: str) -> int:
    """Seconds this email must wait before another try; 0 if it may try now.

    Counted from the audit log, so it holds across API processes and restarts. Refused tries
    are not counted, so the wait always ends. An email that doesn't exist is treated the
    same, so the answer never says which emails do."""
    now = datetime.now(UTC)
    recent = AuditLog.created_at > now - WINDOW
    about = AuditLog.after["email"].astext == email
    last_login = (
        select(func.max(AuditLog.created_at))
        .join(User, User.id == AuditLog.actor_user_id)
        .where(AuditLog.action == "auth.login", recent, User.email == email)
        .scalar_subquery()
    )
    failures = list(
        await session.scalars(
            select(AuditLog.created_at)
            .where(
                AuditLog.action == "auth.login_failed",
                recent,
                about,
                AuditLog.created_at > func.coalesce(last_login, now - WINDOW),
            )
            .order_by(AuditLog.created_at.desc())
            .limit(MAX_WRONG_PASSWORDS)
        )
    )
    if len(failures) < MAX_WRONG_PASSWORDS:
        return 0
    return max(1, int((failures[-1] + WINDOW - now).total_seconds()))


@router.post("/login", response_model=Token)
async def login(
    session: SessionDep,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    remember: Annotated[bool, Form()] = False,
) -> Token:
    # OAuth2's standard form calls the field "username"; for us it is the email.
    email = form.username.replace("\x00", "").strip().lower()[:320]
    # One try at a time per email, so many tries sent together can't slip past the count
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"login:{email}"))))
    if wait := await _wait_before_retry(session, email):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Too many wrong passwords. Try again in {wait // 60 + 1} minutes",
            headers={"Retry-After": str(wait)},
        )
    user = await session.scalar(select(User).where(User.email == email))

    ok = verify_password(form.password, user.password_hash if user else None)
    if not ok or user is None or not user.is_active:
        record_audit(
            session,
            action="auth.login_failed",
            entity_type="user",
            entity_id=user.id if user else None,
            after={"email": email},
        )
        await session.commit()  # keep the record even though the request fails
        # Same message for "no such user", "wrong password" and "inactive": never tell an
        # attacker which emails exist.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return await sessions.start(session, user, remember)


@router.post("/refresh", response_model=Token)
async def refresh(body: RefreshTokenIn, session: SessionDep) -> Token:
    return await sessions.refresh(session, body.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshTokenIn, session: SessionDep) -> None:
    # No access token needed: it may have run out, and signing out must still work
    await sessions.end(session, body.refresh_token)


@router.get("/me", response_model=MeRead)
async def me(user: CurrentUser, session: SessionDep) -> MeRead:
    office = await session.get(Department, user.department_id) if user.department_id else None
    return MeRead.model_validate(user).model_copy(
        update={
            "department_name": office.name if office else None,
            "department_name_mr": office.name_mr if office else None,
        }
    )
