"""The tender notice's checklist values, read before the officer asks for them.

"Continue to checklist" needs a few values from the tender notice, and the AI takes 8 to 10
seconds to read them. The worker therefore reads them while the first bidder's files are
being processed (job "tender.checklist_values"), and the button only has to use them.

The values wait in the job's result. They are used only if the tender papers are still the
same, so a corrigendum added in between is never missed, and no checklist is made before the
officer opens it.
"""

import asyncio
import uuid
from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DocumentStatus, Job, JobStatus, Tender, TenderStatus
from app.services import requirements
from app.services.checklist_starter import Notice
from app.services.checklists import draft_criteria, source_documents
from app.services.jobs import new_job

KIND = "tender.checklist_values"
CHECKLIST_OPEN = (TenderStatus.DRAFT, TenderStatus.PUBLISHED, TenderStatus.BID_CLOSED)
WAIT_SECONDS = 30  # for a reading that has already begun: sooner done than a second one

Clauses = dict[str, dict[str, str | int]]


@dataclass(frozen=True)
class Ahead:
    clauses: Clauses
    notice: Notice | None

    def as_json(self) -> dict[str, object]:
        return {"clauses": self.clauses, "notice": asdict(self.notice) if self.notice else None}


async def _current_job(session: AsyncSession, tender: Tender) -> Job | None:
    """The latest reading, if it was of the tender papers as they are now."""
    job = await session.scalar(
        select(Job)
        .where(Job.kind == KIND, Job.payload["tender_id"].astext == str(tender.id))
        .order_by(Job.created_at.desc())
        .limit(1)
    )
    if job is None:
        return None
    papers = requirements.fingerprint(await source_documents(session, tender.id))
    return job if job.payload.get("files") == papers else None


async def start(session: AsyncSession, tender: Tender) -> Job | None:
    """The job that reads the values, or None if it is not needed: there is a checklist, no
    notice yet, or the papers were read (or are being read) already. The caller commits,
    then enqueues it."""
    if tender.status not in CHECKLIST_OPEN or await draft_criteria(session, tender):
        return None
    documents = await source_documents(session, tender.id)
    if not any(d.doc_type == "nit" and d.status is DocumentStatus.PROCESSED for d in documents):
        return None
    job = await _current_job(session, tender)
    if job is not None and job.status is not JobStatus.FAILED:
        return None
    full = await requirements.latest_job(session, tender)
    if requirements.is_running(full) or await requirements.current_reading(session, tender):
        return None
    files = requirements.fingerprint(documents)
    return new_job(session, KIND, {"tender_id": str(tender.id), "files": files})


async def result(session: AsyncSession, tender: Tender) -> Ahead | None:
    """What was read ahead, waiting for it if the worker is reading right now. None: nothing."""
    job = await _current_job(session, tender)
    for _ in range(WAIT_SECONDS * 2):
        if job is None or job.status is not JobStatus.RUNNING:
            break
        await asyncio.sleep(0.5)
        job = await session.get(Job, uuid.UUID(str(job.id)), populate_existing=True)
    if job is None or job.status is not JobStatus.SUCCEEDED or not job.result:
        return None
    notice = job.result.get("notice")
    return Ahead(job.result.get("clauses") or {}, Notice(**notice) if notice else None)
