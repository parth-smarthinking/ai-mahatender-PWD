"""HTTP access to the status of background jobs."""

import uuid

from fastapi import APIRouter, HTTPException, status

from app.core.db import SessionDep
from app.models import Job, UserRole
from app.modules.identity.dependencies import Staff
from app.modules.jobs.schemas import JobRead
from app.services.access import get_document_for, get_tender_for

router = APIRouter(tags=["documents"])


@router.get("/jobs/{job_id}", response_model=JobRead)
async def get_job(job_id: uuid.UUID, session: SessionDep, user: Staff) -> Job:
    job = await session.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    # A job is visible if the document or tender it works on is visible.
    if document_id := job.payload.get("document_id"):
        await get_document_for(session, user, uuid.UUID(document_id))
    elif tender_id := job.payload.get("tender_id"):
        await get_tender_for(session, user, uuid.UUID(tender_id))
    elif user.role is not UserRole.ADMIN:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return job
