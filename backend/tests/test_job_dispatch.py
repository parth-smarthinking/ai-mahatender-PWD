"""A job whose message was lost is found and sent again, and never done twice.

These tests commit for real, on their own connections: locks between two transactions can't be
seen inside the one rolled-back transaction that the other tests use.
"""

import asyncio
import uuid
from collections import Counter
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import Mock

import pytest
from kombu.exceptions import OperationalError
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.infrastructure.queue.celery_app import celery_app
from app.infrastructure.queue.celery_queue import CeleryJobQueue
from app.infrastructure.storage.s3 import Storage
from app.models import Job, JobStatus
from app.modules.jobs.context import JobContext
from app.modules.jobs.dispatch import (
    BATCH,
    LONGEST_WAIT,
    claim_due,
    dispatch_due,
    dispatch_forever,
    wait_after,
)
from app.modules.jobs.locks import held_keys, lock_key
from app.modules.jobs.service import LOOK_BACK, new_job
from app.workers.registry import KINDS, JobKind
from app.workers.runner import CUT_OFF, run_job
from tests.conftest import RecordingQueue

Sessions = async_sessionmaker[AsyncSession]
KIND = "test.work"


@pytest.fixture
async def sessions(test_database_url: str) -> AsyncIterator[Sessions]:
    engine = create_async_engine(test_database_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    yield factory
    async with factory() as session:
        await session.execute(delete(Job))
        await session.commit()
    await engine.dispose()


@pytest.fixture
def done(monkeypatch: pytest.MonkeyPatch) -> Counter[uuid.UUID]:
    """How often each job's work was done."""
    counted: Counter[uuid.UUID] = Counter()

    async def work(ctx: JobContext) -> dict[str, Any]:
        counted[ctx.job.id] += 1
        await asyncio.sleep(0.2)  # long enough for a second message to arrive meanwhile
        if ctx.job.payload.get("then"):
            ctx.start_after(KIND, {})
        return {}

    monkeypatch.setitem(KINDS, KIND, JobKind(work))
    return counted


async def saved(sessions: Sessions, *, due: bool = True, **values: Any) -> uuid.UUID:
    async with sessions() as session:
        job = new_job(session, values.pop("kind", KIND), values.pop("payload", {}))
        for name, value in values.items():
            setattr(job, name, value)
        if due:
            job.next_dispatch_at = datetime.now(UTC) - timedelta(minutes=1)
        await session.commit()
        return job.id


async def job_of(sessions: Sessions, job_id: uuid.UUID) -> Job:
    async with sessions() as session:
        job = await session.get(Job, job_id)
        assert job is not None
        return job


async def make_due(sessions: Sessions) -> None:
    async with sessions() as session:
        await session.execute(update(Job).values(next_dispatch_at=func.now()))
        await session.commit()


def broken(job_id: uuid.UUID) -> None:
    raise OperationalError("Error 10061 connecting to redis")


async def test_a_redis_outage_after_the_commit_only_delays_the_job(
    sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = await saved(sessions, due=False)
    monkeypatch.setattr(celery_app, "send_task", Mock(side_effect=OperationalError("no redis")))
    CeleryJobQueue().enqueue(job_id)  # what the officer did still succeeds

    queue = RecordingQueue()
    assert await dispatch_due(sessions, queue.enqueue) == 0  # its first message may be on its way
    await make_due(sessions)
    assert await dispatch_due(sessions, broken) == 0  # Redis is still down
    waiting = await job_of(sessions, job_id)
    assert waiting.status is JobStatus.QUEUED and waiting.dispatch_attempts == 0
    assert waiting.next_dispatch_at > datetime.now(UTC)

    await make_due(sessions)
    assert await dispatch_due(sessions, queue.enqueue) == 1
    assert queue.job_ids == [job_id]
    assert (await job_of(sessions, job_id)).dispatch_attempts == 1


async def test_an_outage_in_the_middle_loses_none_of_the_rest(sessions: Sessions) -> None:
    ids = {await saved(sessions) for _ in range(4)}
    sent: list[uuid.UUID] = []

    def second_fails(job_id: uuid.UUID) -> None:
        if len(sent) == 1:
            raise OperationalError("gone")
        sent.append(job_id)

    assert await dispatch_due(sessions, second_fails) == 1
    await make_due(sessions)
    queue = RecordingQueue()
    assert await dispatch_due(sessions, queue.enqueue) == 4  # the first one as well: harmless
    assert set(queue.job_ids) == ids


async def test_two_checks_at_once_send_each_message_once(sessions: Sessions) -> None:
    ids = {await saved(sessions) for _ in range(20)}
    queue = RecordingQueue()
    counts = await asyncio.gather(*(dispatch_due(sessions, queue.enqueue) for _ in range(4)))
    assert sum(counts) == 20
    assert Counter(queue.job_ids) == Counter(ids)


async def test_stopped_after_the_claim_the_job_is_due_again(sessions: Sessions) -> None:
    job_id = await saved(sessions)
    async with sessions() as session:
        assert await claim_due(session) == [job_id]
    # ... and the program stops before the message is sent
    queue = RecordingQueue()
    assert await dispatch_due(sessions, queue.enqueue) == 0
    await make_due(sessions)
    assert await dispatch_due(sessions, queue.enqueue) == 1


async def test_a_second_message_does_not_do_the_work_twice(
    sessions: Sessions, done: Counter[uuid.UUID], test_storage: Storage
) -> None:
    job_id = await saved(sessions)
    queue = RecordingQueue()
    results = await asyncio.gather(
        *(run_job(job_id, sessions, test_storage, queue) for _ in range(3))
    )
    assert sorted(str(r) for r in results) == ["running", "running", "succeeded"]
    assert await run_job(job_id, sessions, test_storage, queue) is JobStatus.SUCCEEDED
    assert done[job_id] == 1


async def test_only_a_running_job_without_its_worker_is_sent_again(
    sessions: Sessions, done: Counter[uuid.UUID], test_storage: Storage
) -> None:
    alive = await saved(sessions, status=JobStatus.RUNNING)
    stopped = await saved(sessions, status=JobStatus.RUNNING)
    queue = RecordingQueue()
    async with sessions() as worker:
        await worker.execute(select(func.pg_advisory_xact_lock(lock_key(alive))))
        async with sessions() as other:
            assert lock_key(alive) in await held_keys(other)
        assert await dispatch_due(sessions, queue.enqueue) == 1
    assert queue.job_ids == [stopped]
    assert (await job_of(sessions, alive)).dispatch_attempts == 0
    assert await run_job(stopped, sessions, test_storage, queue) is JobStatus.SUCCEEDED
    assert done[stopped] == 1

    await make_due(sessions)  # its worker stopped as well: the lock is free now
    assert await dispatch_due(sessions, queue.enqueue) == 1
    assert queue.job_ids[-1] == alive


def test_every_64_bit_lock_name_is_read_back() -> None:
    assert lock_key(uuid.UUID("ffffffff-ffff-ffff-0000-000000000000")) == -1
    assert lock_key(uuid.UUID("7fffffff-ffff-ffff-0000-000000000000")) == 2**63 - 1


@pytest.mark.parametrize("start", ["ffffffff", "80000000", "7fffffff", "00000000"])
async def test_a_held_lock_is_seen_under_its_name(sessions: Sessions, start: str) -> None:
    key = lock_key(uuid.UUID(f"{start}-89ab-cdef-0000-000000000000"))
    async with sessions() as one, sessions() as other:
        await one.execute(select(func.pg_advisory_xact_lock(key)))
        assert key in await held_keys(other)
        await one.rollback()
        assert key not in await held_keys(other)


async def test_a_follow_up_whose_message_was_lost_is_sent_later(
    sessions: Sessions,
    done: Counter[uuid.UUID],
    test_storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = await saved(sessions, payload={"then": True})
    monkeypatch.setattr(celery_app, "send_task", Mock(side_effect=OperationalError("no redis")))
    assert await run_job(first, sessions, test_storage, CeleryJobQueue()) is JobStatus.SUCCEEDED

    await make_due(sessions)
    queue = RecordingQueue()
    assert await dispatch_due(sessions, queue.enqueue) == 1  # not the finished one
    follow_up = queue.job_ids[0]
    assert follow_up != first
    assert await run_job(follow_up, sessions, test_storage, queue) is JobStatus.SUCCEEDED
    assert done[follow_up] == 1


async def test_an_email_that_may_have_gone_out_is_never_sent_again(
    sessions: Sessions, test_storage: Storage, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent = 0

    async def send(ctx: JobContext) -> dict[str, Any]:
        nonlocal sent
        sent += 1
        return {}

    kind = "shortfall.email"
    monkeypatch.setitem(KINDS, kind, replace(KINDS[kind], run=send))
    payload = {"shortfall_id": str(uuid.uuid4())}
    cut_off = await saved(sessions, kind=kind, payload=payload, status=JobStatus.RUNNING)
    queue = RecordingQueue()
    assert await dispatch_due(sessions, queue.enqueue) == 1
    assert await run_job(cut_off, sessions, test_storage, queue) is JobStatus.FAILED
    assert (await job_of(sessions, cut_off)).error == CUT_OFF
    assert sent == 0

    # One that no worker began can't have been sent: two messages for it send one email
    waiting = await saved(sessions, kind=kind, payload=payload)
    await asyncio.gather(*(run_job(waiting, sessions, test_storage, queue) for _ in range(2)))
    await run_job(waiting, sessions, test_storage, queue)
    assert sent == 1


async def test_finished_and_forgotten_jobs_are_left_alone(sessions: Sessions) -> None:
    await saved(sessions, status=JobStatus.SUCCEEDED)
    await saved(sessions, status=JobStatus.FAILED)
    await saved(sessions, created_at=datetime.now(UTC) - LOOK_BACK - timedelta(minutes=5))
    queue = RecordingQueue()
    assert await dispatch_due(sessions, queue.enqueue) == 0


def test_the_wait_grows_and_has_an_end() -> None:
    waits = [wait_after(n) for n in range(1, 60)]
    assert waits[0] == timedelta(minutes=1)
    assert waits == sorted(waits) and waits[-1] == LONGEST_WAIT
    assert BATCH > 0


async def test_the_check_goes_on_after_the_database_was_away(sessions: Sessions) -> None:
    job_id = await saved(sessions)
    queue = RecordingQueue()
    calls = 0

    def flaky() -> AsyncSession:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ConnectionRefusedError("PostgreSQL is down")
        return sessions()

    task = asyncio.create_task(dispatch_forever(flaky, queue.enqueue, 0.01))
    for _ in range(200):
        await asyncio.sleep(0.02)
        if queue.job_ids:
            break
    task.cancel()
    assert queue.job_ids == [job_id]
