"""User management (admins only).

GET   /api/v1/users          list users
POST  /api/v1/users          create a user
PATCH /api/v1/users/{id}     change name, role or active flag

Every change is written to the audit log with what it looked like before and after.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import require_roles
from app.core.db import SessionDep
from app.core.security import hash_password
from app.models import Company, Department, User, UserRole
from app.schemas.user import UserCreate, UserRead, UserUpdate
from app.services.audit import record_audit

router = APIRouter(prefix="/users", tags=["users"])

AdminUser = Annotated[User, Depends(require_roles(UserRole.ADMIN))]


def _snapshot(user: User) -> dict[str, Any]:
    """What we keep in the audit log about a user. Never the password hash."""
    return {
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.value,
        "is_active": user.is_active,
        "company_id": str(user.company_id) if user.company_id else None,
    }


@router.get("", response_model=list[UserRead])
async def list_users(session: SessionDep, _admin: AdminUser) -> list[User]:
    return list(await session.scalars(select(User).order_by(User.created_at)))


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_user(body: UserCreate, session: SessionDep, admin: AdminUser) -> User:
    if await session.scalar(select(User.id).where(User.email == body.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with this email already exists")
    if body.department_id and not await session.get(Department, body.department_id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown department_id")
    if body.company_id and not await session.get(Company, body.company_id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown company_id")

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
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A user with this email already exists"
        ) from None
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


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: uuid.UUID, body: UserUpdate, session: SessionDep, admin: AdminUser
) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.id == admin.id and (body.is_active is False or body.role not in (None, UserRole.ADMIN)):
        # Stops the last admin from locking everyone out by accident.
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You can't remove your own admin access")

    if body.company_id and not await session.get(Company, body.company_id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown company_id")
    before = _snapshot(user)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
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
