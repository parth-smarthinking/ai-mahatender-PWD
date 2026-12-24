"""Creating background jobs and handing them to the worker.

Two records for every job:
- a row in our `jobs` table: the truth about status and progress, which the API and the
  frontend read;
- a small message on the Redis queue ("run job <id>"): only a wake-up call for the worker.

Order matters: commit the row first, then enqueue. If we enqueued first, a fast worker could
look for a row that isn't saved yet. If enqueueing fails after the commit, the job stays
"queued" and can be re-sent; nothing is lost. (The fully robust version of this is called
the "outbox pattern"; we can move to it in hardening.)
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job, JobStatus


class JobQueue(Protocol):
    def enqueue(self, job_id: uuid.UUID) -> None: ...


class CeleryJobQueue:
    def enqueue(self, job_id: uuid.UUID) -> None:
        from app.worker.tasks import run_job_task  # imported here: the API doesn't need
        # Celery loaded until the first job

        run_job_task.delay(str(job_id))


def get_job_queue() -> JobQueue:
    """FastAPI dependency. Tests replace it with a queue that just records job ids."""
    return CeleryJobQueue()


LOOK_BACK = timedelta(days=1)  # nobody waits for an older job any more


async def unfinished_jobs(session: AsyncSession) -> list[uuid.UUID]:
    """The recent jobs that wait or that say they are running, oldest first."""
    rows = await session.scalars(
        select(Job.id)
        .where(
            Job.status.in_((JobStatus.QUEUED, JobStatus.RUNNING)),
            Job.created_at > datetime.now(UTC) - LOOK_BACK,
        )
        .order_by(Job.created_at)
    )
    return list(rows)


def new_job(session: AsyncSession, kind: str, payload: dict[str, Any]) -> Job:
    job = Job(id=uuid.uuid4(), kind=kind, payload=payload)
    session.add(job)
    return job
