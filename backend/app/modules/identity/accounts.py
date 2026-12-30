"""Managing user accounts. Every change is audited, never with the password hash."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import BadRequest, Conflict, Invalid, NotFound
from app.models import Company, Department, User, UserRole
from app.modules.identity import sessions
from app.modules.identity.schemas import UserCreate, UserUpdate
from app.modules.identity.security import hash_password
from app.services.audit import record_audit


def _snapshot(user: User) -> dict[str, Any]:
    """What we keep in the audit log about a user. Never the password hash."""
    return {
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.value,
        "is_active": user.is_active,
        "company_id": str(user.company_id) if user.company_id else None,
    }


async def create_user(body: UserCreate, session: AsyncSession, admin: User) -> User:
    if await session.scalar(select(User.id).where(User.email == body.email)):
        raise Conflict("A user with this email already exists")
    if body.department_id and not await session.get(Department, body.department_id):
        raise Invalid("Unknown department_id")
    if body.company_id and not await session.get(Company, body.company_id):
        raise Invalid("Unknown company_id")

    user = User(
        email=body.email,
        full_name=body.full_name,
        role=body.role,
        password_hash=hash_password(body.password),
        department_id=body.department_id,
        company_id=body.company_id,
    )
    try:
        async with session.begin_nested():
            session.add(user)  # saved here, so user.id is known for the audit entry
    except IntegrityError:  # someone else added the same email a moment ago
        raise Conflict("A user with this email already exists") from None
    record_audit(
        session,
        action="user.created",
        entity_type="user",
        entity_id=user.id,
        actor=admin,
        after=_snapshot(user),
    )
    await session.commit()
    await session.refresh(user)  # load created_at, filled in by the database
    return user


async def update_user(
    user_id: uuid.UUID, body: UserUpdate, session: AsyncSession, admin: User
) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise NotFound("User not found")
    if user.id == admin.id and (body.is_active is False or body.role not in (None, UserRole.ADMIN)):
        # Stops the last admin from locking everyone out by accident.
        raise BadRequest("You can't remove your own admin access")

    if body.company_id and not await session.get(Company, body.company_id):
        raise Invalid("Unknown company_id")
    before = _snapshot(user)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    if not user.is_active:
        await sessions.end_all(session, user.id)  # activated again later, they sign in again
    after = _snapshot(user)
    if after != before:
        record_audit(
            session,
            action="user.updated",
            entity_type="user",
            entity_id=user.id,
            actor=admin,
            before=before,
            after=after,
        )
    await session.commit()
    await session.refresh(user)
    return user
