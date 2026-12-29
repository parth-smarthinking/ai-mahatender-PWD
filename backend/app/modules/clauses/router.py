"""The standard clauses of the divisions' tender papers. For admins only: a saved change is used
in every document made from then on.

GET    /api/v1/clauses?division=&format=&section=&work_type=   in printing order
POST   /api/v1/clauses                                         add one
PATCH  /api/v1/clauses/{id}                                    text, place, labels, lock, on/off
GET    /api/v1/clauses/{id}/history                            every change, who and when
POST   /api/v1/clauses/preview                                 what these kinds of work print
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.db import SessionDep
from app.models import User, UserRole
from app.modules.clauses import service
from app.modules.clauses.schemas import (
    ClauseCreate,
    ClauseHistoryItem,
    ClauseRead,
    ClauseUpdate,
    PreviewRequest,
)
from app.modules.identity.dependencies import require_roles

router = APIRouter(prefix="/clauses", tags=["standard clauses"])

Admin = Annotated[User, Depends(require_roles(UserRole.ADMIN))]


@router.get("", response_model=list[ClauseRead])
async def list_clauses(
    division: str, format: str, session: SessionDep, _user: Admin, section: str | None = None,
    work_type: str | None = None,
) -> list[ClauseRead]:  # fmt: skip
    return await service.list_clauses(session, division, format, section, work_type)


@router.post("", response_model=ClauseRead, status_code=status.HTTP_201_CREATED)
async def create_clause(body: ClauseCreate, session: SessionDep, user: Admin) -> ClauseRead:
    return await service.create_clause(body, session, user)


@router.post("/preview", response_model=list[ClauseRead])
async def preview(body: PreviewRequest, session: SessionDep, _user: Admin) -> list[ClauseRead]:
    return await service.preview(body, session)


@router.patch("/{clause_id}", response_model=ClauseRead)
async def update_clause(
    clause_id: uuid.UUID, body: ClauseUpdate, session: SessionDep, user: Admin
) -> ClauseRead:
    return await service.update_clause(clause_id, body, session, user)


@router.get("/{clause_id}/history", response_model=list[ClauseHistoryItem])
async def history(
    clause_id: uuid.UUID, session: SessionDep, _user: Admin
) -> list[ClauseHistoryItem]:
    return await service.history(clause_id, session)
