"""The tender notice's checklist values, read before the officer asks for them.

"Continue to checklist" needs a few values from the tender notice, and the AI takes 8 to 10
seconds to read them. The worker therefore reads them while the first bidder's files are
being processed (job "tender.checklist_values"), and the button only has to use them.

The values wait in the job's result. They are used only if the tender papers are still the
same, so a corrigendum added in between is never missed, and no checklist is made before the
officer opens it.

Those values fill only the five standard checks. Everything else the tender asks for comes from
the full reading of its papers (job "tender.requirements"). It starts by itself too
(`start_full`), and the first checklist cannot be confirmed before it is done (`require_full`):
otherwise bidders would be checked against the five standard checks only.
"""

import asyncio
import uuid
from dataclasses import asdict, dataclass

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DocumentStatus, Job, JobStatus, Tender, TenderStatus
from app.services import requirements
from app.services.checklist_starter import Notice
from app.services.checklists import active_checklist, draft_criteria, source_documents
from app.services.document_upload import is_pending
from app.services.jobs import JobQueue, new_job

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


async def start_full(session: AsyncSession, tender: Tender) -> Job | None:
    """The job that reads all the tender papers for the checklist, or None if it is not needed
    (a checklist was confirmed, or these papers were read or are being read) or not possible yet
    (no papers, or they are still being checked). A reading that failed is tried again. The
    caller holds the tender lock and commits, then enqueues it."""
    if tender.status not in CHECKLIST_OPEN or await active_checklist(session, tender.id):
        return None
    documents = await source_documents(session, tender.id)
    if any(is_pending(d) for d in documents):
        return None
    if not any(d.status is DocumentStatus.PROCESSED for d in documents):
        return None
    job = await requirements.latest_job(session, tender)
    done = requirements.is_running(job) or (job and job.status is JobStatus.SUCCEEDED)
    if job is not None and done and await requirements.is_current(session, tender, job):
        return None
    files = requirements.fingerprint(documents)
    return new_job(session, requirements.KIND, {"tender_id": str(tender.id), "files": files})


async def require_full(session: AsyncSession, tender: Tender, queue: JobQueue) -> None:
    """Refuse the first confirmation of a checklist until the tender papers were read in full.
    If that reading failed, the officer sees so on the screen and may go on without it. The
    caller holds the tender lock."""
    if await active_checklist(session, tender.id):
        return
    if any(is_pending(d) for d in await source_documents(session, tender.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Wait until the tender files are checked")
    job = await requirements.latest_job(session, tender)
    if job is not None and await requirements.is_current(session, tender, job):
        if requirements.is_running(job):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "AI is still reading the tender papers, so the checklist is not complete yet. "
                "Wait until it has finished.",
            )
        return
    if job := await start_full(session, tender):
        await session.commit()
        queue.enqueue(job.id)
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "The tender papers were not read in full yet. AI is reading them now: open the "
            "checklist again in a few minutes.",
        )
