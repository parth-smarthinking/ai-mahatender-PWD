"""The bidder's side: published tenders and the private pre-submission check.

GET    /api/v1/bidder/company                              my firm
POST   /api/v1/bidder/company                              register my firm (once)
GET    /api/v1/bidder/tenders                              published tenders
GET    /api/v1/bidder/tenders/{id}                         one tender with its criteria
POST   /api/v1/bidder/tenders/{id}/prechecks               start a pre-check
GET    /api/v1/bidder/prechecks                            my firm's pre-checks
GET    /api/v1/bidder/prechecks/{id}                       last checklist + files
POST   /api/v1/bidder/prechecks/{id}/documents             upload a file to check
DELETE /api/v1/bidder/prechecks/{id}/documents/{doc_id}    remove a file (e.g. a blurry scan)
POST   /api/v1/bidder/prechecks/{id}/run                   (re)build the checklist

Only users with the bidder role, and a pre-check is visible only to users of its own firm.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from app.core.db import SessionDep
from app.infrastructure.ai.llm import LLMClient, get_bidder_llm
from app.infrastructure.queue.celery_queue import get_job_queue
from app.infrastructure.storage.s3 import Storage, get_storage
from app.models import Company, Tender, User, UserRole
from app.modules.bids.schemas import CompanyIn, CompanyRead
from app.modules.documents.schemas import DocumentUploaded
from app.modules.identity.dependencies import require_roles
from app.modules.jobs.service import JobQueue
from app.modules.prechecks import service
from app.modules.prechecks.schemas import (
    BidderTender,
    BidderTenderDetail,
    PrecheckRead,
)

router = APIRouter(prefix="/bidder", tags=["bidder"])

Bidder = Annotated[User, Depends(require_roles(UserRole.BIDDER))]
LLMDep = Annotated[LLMClient | None, Depends(get_bidder_llm)]


# --- helpers ------------------------------------------------------------------------------


# --- my firm ------------------------------------------------------------------------------


@router.get("/company", response_model=CompanyRead)
async def my_company(session: SessionDep, user: Bidder) -> Company:
    return await service.my_company(session, user)


@router.post("/company", response_model=CompanyRead, status_code=status.HTTP_201_CREATED)
async def register_company(body: CompanyIn, session: SessionDep, user: Bidder) -> Company:
    return await service.register_company(body, session, user)


# --- tenders ------------------------------------------------------------------------------


@router.get("/tenders", response_model=list[BidderTender])
async def published_tenders(
    session: SessionDep, _user: Bidder, work_category: str | None = None
) -> list[Tender]:
    return await service.published_tenders(session, _user, work_category)


@router.get("/tenders/{tender_id}", response_model=BidderTenderDetail)
async def published_tender(
    tender_id: uuid.UUID, session: SessionDep, _user: Bidder
) -> BidderTenderDetail:
    return await service.published_tender(tender_id, session, _user)


# --- pre-checks ---------------------------------------------------------------------------


@router.post(
    "/tenders/{tender_id}/prechecks",
    response_model=PrecheckRead,
    status_code=status.HTTP_201_CREATED,
)
async def start_precheck(tender_id: uuid.UUID, session: SessionDep, user: Bidder) -> PrecheckRead:
    return await service.start_precheck(tender_id, session, user)


@router.get("/prechecks", response_model=list[PrecheckRead])
async def my_prechecks(session: SessionDep, user: Bidder) -> list[PrecheckRead]:
    return await service.my_prechecks(session, user)


@router.get("/prechecks/{precheck_id}", response_model=PrecheckRead)
async def get_precheck(precheck_id: uuid.UUID, session: SessionDep, user: Bidder) -> PrecheckRead:
    return await service.get_precheck(precheck_id, session, user)


@router.post(
    "/prechecks/{precheck_id}/documents",
    response_model=DocumentUploaded,
    status_code=status.HTTP_201_CREATED,
)
async def upload_precheck_document(
    precheck_id: uuid.UUID,
    session: SessionDep,
    user: Bidder,
    storage: Annotated[Storage, Depends(get_storage)],
    queue: Annotated[JobQueue, Depends(get_job_queue)],
    file: Annotated[UploadFile, File()],
    doc_type: Annotated[str | None, Form(pattern=r"^[a-z][a-z0-9_]{2,79}$")] = None,
) -> DocumentUploaded:
    return await service.upload_precheck_document(
        precheck_id, session, user, storage, queue, file, doc_type
    )


@router.delete(
    "/prechecks/{precheck_id}/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_precheck_document(
    precheck_id: uuid.UUID,
    document_id: uuid.UUID,
    session: SessionDep,
    user: Bidder,
    storage: Annotated[Storage, Depends(get_storage)],
) -> None:
    await service.delete_precheck_document(precheck_id, document_id, session, user, storage)


@router.post("/prechecks/{precheck_id}/run", response_model=PrecheckRead)
async def run(
    precheck_id: uuid.UUID, session: SessionDep, user: Bidder, llm: LLMDep
) -> PrecheckRead:
    return await service.run(precheck_id, session, user, llm)
