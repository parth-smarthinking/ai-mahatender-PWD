"""Sending a job's message (again) when it may have been lost.

A job row is saved in the same transaction as the work it belongs to, and its message goes to
Redis after that. Between the two the program can stop, or Redis can be down. So the row itself
says when to look again (`next_dispatch_at`), and this check, a few times a minute, finds the
jobs whose time has come:

    queued                      the message was lost, or the queue is long: send it again
    running, its lock is free   the worker was stopped in the middle: send it again
    running, its lock is held   it is being done: look again later

1. Claim: the due rows get their next time and this is committed. Two checks at once never
   claim the same row (SKIP LOCKED).
2. Send the messages. If the program stops here, the rows are due again at that next time.
   If Redis is down, they are due again soon, and it does not count as an attempt.

A message can therefore arrive twice, never not at all. That is harmless: the runner starts
only a job that is not done and whose lock is free (app/workers/runner.py). An email that was
cut off is not sent again by it: that job is marked failed, and the officer decides.

A job older than LOOK_BACK is not sent again: nobody waits for it any more.
"""

import asyncio
import logging
import uuid
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job, JobStatus
from app.modules.jobs.locks import held_keys, lock_key
from app.modules.jobs.service import LOOK_BACK

log = logging.getLogger(__name__)

FIRST_WAIT = timedelta(seconds=30)  # doubled after every message
LONGEST_WAIT = timedelta(hours=1)  # a long queue must not fill up with copies
STILL_RUNNING = timedelta(minutes=1)
BROKER_DOWN = timedelta(seconds=30)
BATCH = 100

Sessions = Callable[[], AbstractAsyncContextManager[AsyncSession]]
Publish = Callable[[uuid.UUID], None]  # raises if the message could not be sent


def wait_after(attempts: int) -> timedelta:
    return min(FIRST_WAIT * 2 ** min(attempts, 20), LONGEST_WAIT)


async def claim_due(session: AsyncSession) -> list[uuid.UUID]:
    """The jobs whose message must be sent now. Each gets its next time; committed here."""
    due = list(
        await session.scalars(
            select(Job)
            .where(
                Job.status.in_((JobStatus.QUEUED, JobStatus.RUNNING)),
                Job.next_dispatch_at <= func.now(),
                Job.created_at > func.now() - LOOK_BACK,
            )
            .order_by(Job.next_dispatch_at)
            .limit(BATCH)
            .with_for_update(skip_locked=True)
        )
    )
    # Read after the rows are locked: a job that is running now can't finish in between.
    held = await held_keys(session) if due else set()
    claimed = []
    for job in due:
        if job.status is JobStatus.RUNNING and lock_key(job.id) in held:
            job.next_dispatch_at = func.now() + STILL_RUNNING
            continue
        job.dispatch_attempts += 1
        job.next_dispatch_at = func.now() + wait_after(job.dispatch_attempts)
        claimed.append(job.id)
    await session.commit()
    return claimed


async def _not_sent(session: AsyncSession, job_ids: list[uuid.UUID]) -> None:
    await session.execute(
        update(Job)
        .where(Job.id.in_(job_ids))
        .values(
            next_dispatch_at=func.now() + BROKER_DOWN,
            dispatch_attempts=func.greatest(Job.dispatch_attempts - 1, 0),
        )
        .execution_options(synchronize_session=False)
    )
    await session.commit()


async def dispatch_due(sessions: Sessions, publish: Publish) -> int:
    """One check. Returns how many messages were sent."""
    async with sessions() as session:
        claimed = await claim_due(session)
    for sent, job_id in enumerate(claimed):
        try:
            await asyncio.to_thread(publish, job_id)
        except Exception as exc:
            left = claimed[sent:]
            log.warning("the queue can't be reached (%s): %d jobs wait", exc, len(left))
            async with sessions() as session:
                await _not_sent(session, left)
            return sent
    if claimed:
        log.info("sent the messages of %d unfinished jobs again", len(claimed))
    return len(claimed)


async def dispatch_forever(sessions: Sessions, publish: Publish, every: float) -> None:
    """Check until cancelled. A check that fails (the database is down) is only logged."""
    while True:
        await asyncio.sleep(every)
        try:
            await dispatch_due(sessions, publish)
        except Exception as exc:
            log.warning("could not look for unfinished jobs: %s: %s", type(exc).__name__, exc)
