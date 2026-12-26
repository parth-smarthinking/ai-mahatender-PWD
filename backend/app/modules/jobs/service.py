"""Creating background jobs and handing them to the worker.

Two records for every job:
- a row in our `jobs` table: the truth about status and progress, which the API and the
  frontend read;
- a small message on the Redis queue ("run job <id>"): only a wake-up call for the worker.

Order matters: commit the row first, then enqueue. If we enqueued first, a fast worker could
look for a row that isn't saved yet. If enqueueing fails after the commit, nothing is lost: the
row says when to send its message again (dispatch.py).
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job, JobStatus


class JobQueue(Protocol):
    def enqueue(self, job_id: uuid.UUID) -> None: ...


STUCK_AFTER = timedelta(minutes=20)  # a worker that stopped leaves its job "running"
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


def is_running(job: Job | None) -> bool:
    """Is it waiting or being done? After STUCK_AFTER it counts as stopped: it may be started
    anew."""
    return (
        job is not None
        and job.status in (JobStatus.QUEUED, JobStatus.RUNNING)
        and datetime.now(UTC) - job.created_at < STUCK_AFTER
    )
