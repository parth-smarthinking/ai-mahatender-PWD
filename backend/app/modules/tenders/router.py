"""Tender creation, paper intake, publication, and tender reads."""

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status

from app.core.db import SessionDep
from app.infrastructure.ai.llm import LLMClient, get_llm
from app.infrastructure.queue.celery_queue import get_job_queue
from app.infrastructure.storage.s3 import Storage, get_storage
from app.models import Tender, TenderStatus
from app.modules.identity.dependencies import Officer, Staff
from app.modules.jobs.service import JobQueue
from app.modules.tenders import intake, service
from app.modules.tenders.schemas import (
    PapersRead,
    TenderCreate,
    TenderRead,
    TenderRegion,
)
from app.services.access import get_tender_for

log = logging.getLogger(__name__)
router = APIRouter(prefix="/tenders", tags=["tenders"])

StorageDep = Annotated[Storage, Depends(get_storage)]
QueueDep = Annotated[JobQueue, Depends(get_job_queue)]


@router.post("", response_model=TenderRead, status_code=status.HTTP_201_CREATED)
async def create_tender(body: TenderCreate, session: SessionDep, user: Officer) -> Tender:
    return await service.create_tender(body, session, user)


@router.post("/read-papers", response_model=PapersRead)
async def read_tender_papers(
    session: SessionDep,
    user: Officer,
    llm: Annotated[LLMClient | None, Depends(get_llm)],
    files: Annotated[list[UploadFile], File()],
) -> PapersRead:
    """Upload tender, first step: what each file contains and the tender's details found in
    them, each with the file, page and words it came from. Nothing is saved: the officer
    checks and corrects the details, then sends them with the files to /tenders/upload."""
    return await intake.read_tender_papers(session, user, llm, files)


@router.post("/upload", response_model=TenderRead, status_code=status.HTTP_201_CREATED)
async def upload_tender(
    session: SessionDep,
    storage: StorageDep,
    queue: QueueDep,
    user: Officer,
    llm: Annotated[LLMClient | None, Depends(get_llm)],
    files: Annotated[list[UploadFile], File()],
    # What each file contains, in the same order: "notice", "notice,dtp"... None: found here
    kinds: Annotated[list[str] | None, Form()] = None,
    # True: the officer has seen the details read from the files (POST /tenders/read-papers),
    # so what is sent is final and an empty one stays empty. False: read from the files, and
    # what is sent is used instead.
    reviewed: Annotated[bool, Form()] = False,
    reference_no: Annotated[str | None, Form()] = None,
    title: Annotated[str | None, Form()] = None,
    estimated_cost: Annotated[str | None, Form()] = None,
    emd_amount: Annotated[str | None, Form()] = None,
    bid_submission_end: Annotated[str | None, Form()] = None,  # ISO date-time, India time
    completion_months: Annotated[str | None, Form()] = None,
    department_id: Annotated[uuid.UUID | None, Form()] = None,
    region: Annotated[str | None, Form()] = None,
) -> Tender:
    """Upload tender: a tender from its papers (notice, DTP, BOQ: separate files or one PDF),
    which become its documents. A PDF that holds several of them is stored once.

    The details are the ones the officer checked on the screen. If they were not checked
    (reviewed is false), they are read from the files' text by code (paper_facts.py), and
    what is still missing by the AI, whose answer is checked against the text
    (tender_details.py).

    Without a reference the tender gets UPLOAD-<date-time>-<4 letters>; without a name of work,
    the file's name. Only the estimated cost has no stand-in: 422 {code: "no_cost"} asks for
    it."""
    return await intake.upload_tender(
        session,
        storage,
        queue,
        user,
        llm,
        files,
        kinds,
        reviewed,
        reference_no,
        title,
        estimated_cost,
        emd_amount,
        bid_submission_end,
        completion_months,
        department_id,
        region,
    )


@router.get("", response_model=list[TenderRead])
async def list_tenders(
    session: SessionDep,
    user: Staff,
    work_category: str | None = None,
    # ?status=published in the URL ("status" is taken by the fastapi import, hence the alias)
    tender_status: Annotated[TenderStatus | None, Query(alias="status")] = None,
) -> list[Tender]:
    return await service.list_tenders(session, user, work_category, tender_status)


@router.get("/{tender_id}", response_model=TenderRead)
async def get_tender(tender_id: uuid.UUID, session: SessionDep, user: Staff) -> Tender:
    return await get_tender_for(session, user, tender_id)


@router.put("/{tender_id}/region", response_model=TenderRead)
async def set_tender_region(
    tender_id: uuid.UUID, body: TenderRegion, session: SessionDep, user: Officer
) -> Tender:
    """Set or change the tender's PWD region (None clears it). Recorded in the audit log."""
    return await service.set_tender_region(tender_id, body, session, user)


@router.post("/{tender_id}/publish", response_model=TenderRead)
async def publish_tender(tender_id: uuid.UUID, session: SessionDep, user: Officer) -> Tender:
    """Draft -> published: from now on bidders can see it and run pre-checks against it."""
    return await service.publish_tender(tender_id, session, user)
