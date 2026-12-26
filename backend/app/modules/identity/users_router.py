"""User management (admins only).

GET   /api/v1/users               list users
GET   /api/v1/users/departments   the offices a user can belong to
POST  /api/v1/users               create a user
PATCH /api/v1/users/{id}          change name, role or active flag

Every change is written to the audit log with what it looked like before and after.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import select

from app.core.db import SessionDep
from app.models import Department, User, UserRole
from app.modules.identity import accounts
from app.modules.identity.dependencies import require_roles
from app.modules.identity.schemas import DepartmentRead, UserCreate, UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])

AdminUser = Annotated[User, Depends(require_roles(UserRole.ADMIN))]


@router.get("", response_model=list[UserRead])
async def list_users(session: SessionDep, _admin: AdminUser) -> list[User]:
    return list(await session.scalars(select(User).order_by(User.created_at)))


@router.get("/departments", response_model=list[DepartmentRead])
async def list_departments(session: SessionDep, _admin: AdminUser) -> list[Department]:
    return list(await session.scalars(select(Department).order_by(Department.name)))


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_user(body: UserCreate, session: SessionDep, admin: AdminUser) -> User:
    return await accounts.create_user(body, session, admin)


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: uuid.UUID, body: UserUpdate, session: SessionDep, admin: AdminUser
) -> User:
    return await accounts.update_user(user_id, body, session, admin)
