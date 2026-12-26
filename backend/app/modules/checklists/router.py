"""Eligibility criteria of a tender.

GET    /api/v1/criteria-templates                              templates we have
POST   /api/v1/tenders/{id}/criteria/from-template             fill C1..C8 from the template
GET    /api/v1/tenders/{id}/criteria                           criteria + rupee thresholds
POST   /api/v1/tenders/{id}/criteria                           add a custom criterion
PATCH  /api/v1/tenders/{id}/criteria/{criterion_id}            edit
DELETE /api/v1/tenders/{id}/criteria/{criterion_id}            remove
GET    /api/v1/tenders/{id}/requirements                          AI suggestions
POST   /api/v1/tenders/{id}/requirements/read                     AI reads the tender papers
POST   /api/v1/tenders/{id}/requirements/add                      add the ticked ones

Changing criteria is allowed only until evaluation starts, and every change is audited:
rules must not move once bids are being judged against them.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.db import SessionDep
from app.infrastructure.ai.llm import LLMClient, get_llm
from app.infrastructure.queue.celery_queue import get_job_queue
from app.infrastructure.storage.s3 import Storage, get_storage
from app.models import (
    User,
    UserRole,
)
from app.modules.checklists import history, service
from app.modules.checklists.schemas import (
    ChecklistRead,
    ChecklistVersion,
    ConfirmChecklist,
    CriterionCreate,
    CriterionRead,
    CriterionUpdate,
    NitReadStarted,
    PickSuggestions,
    RequirementsRead,
    TemplateInfo,
)
from app.modules.identity.dependencies import require_roles
from app.modules.jobs.service import JobQueue

router = APIRouter(tags=["criteria"])

Staff = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER, UserRole.EVALUATOR))
]
Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
LLMDep = Annotated[LLMClient | None, Depends(get_llm)]  # None when AI is disabled


@router.get("/tenders/{tender_id}/criteria/checklist", response_model=ChecklistRead | None)
async def get_checklist(
    tender_id: uuid.UUID,
    session: SessionDep,
    user: Staff,
) -> ChecklistRead | None:
    return await service.get_checklist(tender_id, session, user)


@router.get("/tenders/{tender_id}/criteria/versions", response_model=list[ChecklistVersion])
async def checklist_versions(
    tender_id: uuid.UUID, session: SessionDep, user: Staff
) -> list[ChecklistVersion]:
    """Every confirmed version, the newest first."""
    return await history.versions(tender_id, session, user)


@router.post("/tenders/{tender_id}/criteria/prepare", response_model=list[CriterionRead])
async def prepare_checklist(
    tender_id: uuid.UUID,
    session: SessionDep,
    user: Officer,
    storage: Annotated[Storage, Depends(get_storage)],
    llm: LLMDep,
) -> list[CriterionRead]:
    """The draft checklist. Made on first use from the tender notice (if the AI is on), the
    tender record and the department's template. The clear requirements the AI found are
    ticked by the system; the officer fills the gaps."""
    return await service.prepare_checklist(tender_id, session, user, storage, llm)


@router.post("/tenders/{tender_id}/criteria/confirm", response_model=ChecklistRead)
async def confirm_checklist(
    tender_id: uuid.UUID,
    session: SessionDep,
    user: Officer,
    body: ConfirmChecklist | None = None,
) -> ChecklistRead:
    return await service.confirm_checklist(tender_id, session, user, body)


# --- AI suggestions from the tender papers -----------------------------------------------


@router.get("/tenders/{tender_id}/requirements", response_model=RequirementsRead)
async def get_requirements(
    tender_id: uuid.UUID,
    session: SessionDep,
    user: Staff,
    llm: LLMDep,
    storage: Annotated[Storage, Depends(get_storage)],
) -> RequirementsRead:
    return await service.get_requirements(tender_id, session, user, llm, storage)


@router.post(
    "/tenders/{tender_id}/requirements/read",
    response_model=RequirementsRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_reading(
    tender_id: uuid.UUID,
    session: SessionDep,
    user: Officer,
    llm: LLMDep,
    queue: Annotated[JobQueue, Depends(get_job_queue)],
) -> RequirementsRead:
    """The AI reads every page of the tender's DTP, notice and corrigenda, in the background."""
    return await service.start_reading(tender_id, session, user, llm, queue)


@router.post("/tenders/{tender_id}/requirements/add", response_model=list[CriterionRead])
async def add_requirements(
    tender_id: uuid.UUID,
    body: PickSuggestions,
    session: SessionDep,
    user: Officer,
    storage: Annotated[Storage, Depends(get_storage)],
) -> list[CriterionRead]:
    """Put the suggestions the officer ticked on the draft checklist."""
    return await service.add_requirements(tender_id, body, session, user, storage)


# --- templates ---------------------------------------------------------------------------


@router.get("/criteria-templates", response_model=list[TemplateInfo])
async def list_templates(_user: Staff) -> list[TemplateInfo]:
    return await service.list_templates(_user)


@router.post(
    "/tenders/{tender_id}/criteria/from-template",
    response_model=list[CriterionRead],
    status_code=status.HTTP_201_CREATED,
)
async def apply_template(
    tender_id: uuid.UUID,
    session: SessionDep,
    user: Officer,
    replace: Annotated[bool, Query(description="delete existing criteria first")] = False,
) -> list[CriterionRead]:
    return await service.apply_template(tender_id, session, user, replace)


@router.post(
    "/tenders/{tender_id}/criteria/from-nit",
    response_model=NitReadStarted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def criteria_from_nit(
    tender_id: uuid.UUID,
    session: SessionDep,
    user: Officer,
    queue: Annotated[JobQueue, Depends(get_job_queue)],
    llm: LLMDep,
    document_id: Annotated[uuid.UUID | None, Query(description="default: latest NIT")] = None,
) -> NitReadStarted:
    """Start a background job: the AI reads the tender's NIT and sets the criteria from it
    (replacing any existing ones). 202 = accepted, follow the job."""
    return await service.criteria_from_nit(tender_id, session, user, queue, llm, document_id)


# --- criteria of a tender ----------------------------------------------------------------


@router.get("/tenders/{tender_id}/criteria", response_model=list[CriterionRead])
async def list_criteria(
    tender_id: uuid.UUID, session: SessionDep, user: Staff
) -> list[CriterionRead]:
    return await service.list_criteria(tender_id, session, user)


@router.post(
    "/tenders/{tender_id}/criteria",
    response_model=CriterionRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_criterion(
    tender_id: uuid.UUID, body: CriterionCreate, session: SessionDep, user: Officer
) -> CriterionRead:
    return await service.add_criterion(tender_id, body, session, user)


@router.patch("/tenders/{tender_id}/criteria/{criterion_id}", response_model=CriterionRead)
async def update_criterion(
    tender_id: uuid.UUID,
    criterion_id: uuid.UUID,
    body: CriterionUpdate,
    session: SessionDep,
    user: Officer,
) -> CriterionRead:
    return await service.update_criterion(tender_id, criterion_id, body, session, user)


@router.delete(
    "/tenders/{tender_id}/criteria/{criterion_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_criterion(
    tender_id: uuid.UUID, criterion_id: uuid.UUID, session: SessionDep, user: Officer
) -> None:
    await service.delete_criterion(tender_id, criterion_id, session, user)
