"""Celery tasks: thin wrappers that hand a job id to the async job runner.

Celery tasks are ordinary (sync) functions, so each one starts its own event loop with
`asyncio.run`, and its own database engine for that loop.
"""

import asyncio
import logging
import uuid
from typing import Any

from celery.signals import worker_ready
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.infrastructure.ai.llm import get_background_llm
from app.infrastructure.queue.celery_app import JOB_TASK_NAME, celery_app
from app.infrastructure.queue.celery_queue import CeleryJobQueue
from app.infrastructure.storage.s3 import JOB_WAITS, Storage
from app.modules.jobs.service import unfinished_jobs
from app.workers.runner import run_job

log = logging.getLogger(__name__)


async def _run(job_id: uuid.UUID) -> None:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        await run_job(
            job_id,
            async_sessionmaker(engine, expire_on_commit=False),
            Storage(waits=JOB_WAITS),
            CeleryJobQueue(),  # follow-up jobs go back on the same queue
            get_background_llm(),  # flex tier: background work nobody waits for
        )
    finally:
        await engine.dispose()


@celery_app.task(name=JOB_TASK_NAME)
def run_job_task(job_id: str) -> None:
    asyncio.run(_run(uuid.UUID(job_id)))


async def _unfinished() -> list[uuid.UUID]:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with async_sessionmaker(engine)() as session:
            return await unfinished_jobs(session)
    finally:
        await engine.dispose()


@worker_ready.connect
def continue_unfinished(**_: Any) -> None:
    """A worker that was stopped (a restart, a power cut) leaves its jobs behind: start them
    again. A job that another worker is doing, or that is already queued, is not done twice
    (see run_job)."""
    try:
        for job_id in asyncio.run(_unfinished()):
            run_job_task.delay(str(job_id))
    except Exception:  # new jobs must run even if this look-back does not work
        log.exception("could not look for unfinished jobs")
