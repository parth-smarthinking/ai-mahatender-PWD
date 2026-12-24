"""Runs one background job and keeps its row in `jobs` up to date.

    queued ──> running ──> succeeded   (then any follow-up jobs are enqueued)
                      └──> failed      (error saved; the document is marked failed too)

A job holds a database lock while it runs. The lock goes when its process goes, so a job that
says "running" but whose lock is free was cut off (the process was killed, the computer
restarted): it is started again, at most MAX_RESTARTS times.

Every AI call a job makes is counted (app/ai/usage.py) and the totals are kept in
`result["ai_usage"]`, also when the job fails: a failed job may have paid for calls.

Each job kind has a handler: an async function that receives a JobContext, does the work and
returns a small result dict. Handlers know nothing about Celery, so tests call them directly.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import LLMClient
from app.ai.usage import UsageMeter
from app.jobs.check_bid import check_bid_job
from app.jobs.context import JobContext
from app.jobs.criteria_from_nit import criteria_from_nit
from app.jobs.extract_document import extract_document_job
from app.jobs.find_parts import find_parts_job
from app.jobs.find_signatures import KIND as SIGNATURES
from app.jobs.find_signatures import find_signatures_job
from app.jobs.inspect_document import StoredFileError, inspect_document
from app.jobs.read_checklist_values import read_checklist_values
from app.jobs.read_page_words import KIND as PAGE_WORDS
from app.jobs.read_page_words import read_page_words
from app.jobs.read_requirements import read_requirements_job
from app.jobs.send_shortfall_email import send_shortfall_email
from app.models import (
    Bid,
    BidShortfall,
    Document,
    DocumentStatus,
    EmailStatus,
    Job,
    JobStatus,
)
from app.services.jobs import JobQueue
from app.services.storage import Storage

log = logging.getLogger(__name__)

Handler = Callable[[JobContext], Awaitable[dict[str, Any]]]

HANDLERS: dict[str, Handler] = {
    "document.inspect": inspect_document,
    "document.extract": extract_document_job,
    "document.find_parts": find_parts_job,
    PAGE_WORDS: read_page_words,
    SIGNATURES: find_signatures_job,
    "bid.check": check_bid_job,
    "tender.criteria_from_nit": criteria_from_nit,
    "tender.checklist_values": read_checklist_values,
    "tender.requirements": read_requirements_job,
    "shortfall.email": send_shortfall_email,
}

EXTRAS = {PAGE_WORDS, SIGNATURES}
MAX_RESTARTS = 2  # a file that stops the worker every time must not do so for ever
RESTARTS = "restarts"  # in the job's payload
ONCE = {"shortfall.email"}  # cut off, it may have done its work: a person decides
CUT_OFF = "The work was cut off because the worker stopped. Please start it again."

SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]


async def run_job(
    job_id: uuid.UUID,
    session_factory: SessionFactory,
    storage: Storage,
    queue: JobQueue,
    llm: LLMClient | None = None,
) -> JobStatus | None:
    # The first session only keeps the lock: its transaction stays open until the job ends.
    async with session_factory() as guard, session_factory() as session:
        if not await guard.scalar(select(func.pg_try_advisory_xact_lock(_lock_key(job_id)))):
            log.info("job %s is being done by another process, skipping", job_id)
            return JobStatus.RUNNING
        job = await session.get(Job, job_id)
        if job is None:
            log.warning("job %s not found", job_id)
            return None
        # Queues may deliver a message twice (e.g. after a worker restart). Only a queued or
        # cut-off job is started, so the same work never runs twice.
        if job.status not in (JobStatus.QUEUED, JobStatus.RUNNING):
            log.info("job %s already %s, skipping", job_id, job.status.value)
            return job.status
        if job.status is JobStatus.RUNNING:
            restarts = int(job.payload.get(RESTARTS, 0)) + 1
            if job.kind in ONCE or restarts > MAX_RESTARTS:
                await _mark_failed(session, job_id, CUT_OFF, file_ok=True)
                return JobStatus.FAILED
            log.warning("job %s (%s) was cut off, starting it again", job_id, job.kind)
            job.payload = {**job.payload, RESTARTS: restarts}
            job.progress = 0
            job.result = None

        job.status = JobStatus.RUNNING
        job.started_at = datetime.now(UTC)
        await session.commit()

        meter = UsageMeter(llm) if llm is not None else None
        context = JobContext(session=session, storage=storage, job=job, llm=meter)
        try:
            handler = HANDLERS[job.kind]
            result = await handler(context)
        except Exception as exc:
            log.exception("job %s (%s) failed", job_id, job.kind)
            await session.rollback()  # throw away the handler's half-done changes
            await _mark_failed(
                session,
                job_id,
                f"{type(exc).__name__}: {exc}",
                file_ok=not isinstance(exc, StoredFileError),
                usage=_usage(meter),
            )
            return JobStatus.FAILED

        job.status = JobStatus.SUCCEEDED
        job.progress = 100
        usage = _usage(meter)
        job.result = {**result, "ai_usage": usage} if usage else result
        job.finished_at = datetime.now(UTC)
        await session.commit()

        for follow_up in context.follow_ups:  # saved in the commit above, so safe to start
            queue.enqueue(follow_up)
        return JobStatus.SUCCEEDED


def _lock_key(job_id: uuid.UUID) -> int:
    """Postgres locks are named by a 64-bit number."""
    return int.from_bytes(job_id.bytes[:8], signed=True)


def _usage(meter: UsageMeter | None) -> dict[str, Any] | None:
    """The job's AI totals, or None if it made no AI call."""
    if meter is None or not meter.calls:
        return None
    return meter.summary()


async def _mark_failed(
    session: AsyncSession,
    job_id: uuid.UUID,
    error: str,
    *,
    file_ok: bool,
    usage: dict[str, Any] | None = None,
) -> None:
    job = await session.get(Job, job_id)
    if job is None:
        return
    job.status = JobStatus.FAILED
    job.error = error[:2000]
    job.result = {"ai_usage": usage} if usage else None  # no half-way progress left behind
    job.finished_at = datetime.now(UTC)
    if job.kind == "bid.check":
        bid = await session.get(Bid, uuid.UUID(job.payload["bid_id"]), with_for_update=True)
        if bid is not None and (bid.ai_check or {}).get("job") == str(job.id):
            bid.ai_check = {**(bid.ai_check or {}), "status": "failed"}
    if job.kind == "shortfall.email":
        shortfall = await session.get(BidShortfall, uuid.UUID(job.payload["shortfall_id"]))
        if shortfall is not None and shortfall.email_status is EmailStatus.QUEUED:
            shortfall.email_status = EmailStatus.FAILED
            shortfall.email_error = error[:1000]
    # Without its words or signatures a file is as good as before: these can be read later
    if (document_id := job.payload.get("document_id")) and job.kind not in EXTRAS:
        document = await session.get(Document, uuid.UUID(document_id))
        if document is not None and job.kind == "document.find_parts":
            document.quality = {**document.quality, "parts_status": "failed"}
        elif document is not None:
            document.status = DocumentStatus.FAILED
            if job.kind == "document.extract":
                # The AI failed, but the file itself passed inspection: people can still use it.
                if file_ok and document.quality.get("readable"):
                    document.status = DocumentStatus.PROCESSED
                document.quality = {**document.quality, "ai_status": "failed"}
    await session.commit()
