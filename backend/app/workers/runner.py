"""Runs one background job and keeps its row in `jobs` up to date.

    queued ──> running ──> succeeded   (then any follow-up jobs are enqueued)
                      └──> failed      (error saved; the feature marks its own rows too)

A job holds a database lock while it runs. The lock goes when its process goes, so a job that
says "running" but whose lock is free was cut off (the process was killed, the computer
restarted): it is started again, at most MAX_RESTARTS times.

Every AI call a job makes is counted (app/infrastructure/ai/usage.py) and the totals are kept in
`result["ai_usage"]`, also when the job fails: a failed job may have paid for calls.

Each job kind has a handler: an async function that receives a JobContext, does the work and
returns a small result dict. Handlers know nothing about Celery, so tests call them directly.
"""

import logging
import uuid
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.ai.llm import LLMClient
from app.infrastructure.ai.usage import UsageMeter
from app.infrastructure.storage.s3 import Storage
from app.models import Job, JobStatus
from app.modules.jobs.context import JobContext
from app.modules.jobs.locks import lock_key
from app.modules.jobs.service import JobQueue
from app.workers.registry import KINDS

log = logging.getLogger(__name__)

MAX_RESTARTS = 2  # a file that stops the worker every time must not do so for ever
RESTARTS = "restarts"  # in the job's payload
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
        if not await guard.scalar(select(func.pg_try_advisory_xact_lock(lock_key(job_id)))):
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
            kind = KINDS.get(job.kind)
            if (kind is not None and kind.once) or restarts > MAX_RESTARTS:
                await _mark_failed(session, job_id, CUT_OFF)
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
            result = await KINDS[job.kind].run(context)
        except Exception as exc:
            log.exception("job %s (%s) failed", job_id, job.kind)
            await session.rollback()  # throw away the handler's half-done changes
            message = f"{type(exc).__name__}: {exc}"
            await _mark_failed(session, job_id, message, exc, usage=_usage(meter))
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


def _usage(meter: UsageMeter | None) -> dict[str, Any] | None:
    """The job's AI totals, or None if it made no AI call."""
    if meter is None or not meter.calls:
        return None
    return meter.summary()


async def _mark_failed(
    session: AsyncSession,
    job_id: uuid.UUID,
    error: str,
    exc: Exception | None = None,
    *,
    usage: dict[str, Any] | None = None,
) -> None:
    job = await session.get(Job, job_id)
    if job is None:
        return
    job.status = JobStatus.FAILED
    job.error = error[:2000]
    job.result = {"ai_usage": usage} if usage else None  # no half-way progress left behind
    job.finished_at = datetime.now(UTC)
    kind = KINDS.get(job.kind)
    if kind is not None and kind.failed is not None:
        await kind.failed(session, job, exc)
    await session.commit()
