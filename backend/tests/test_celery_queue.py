"""The publisher, worker, and legacy CLI agree on the job message contract."""

import time
from threading import Event
from unittest.mock import Mock
from uuid import UUID

import pytest
from kombu.exceptions import OperationalError

from app.infrastructure.queue.celery_app import celery_app
from app.infrastructure.queue.celery_queue import RETRY, CeleryJobQueue, _sender, get_job_queue
from app.worker.celery_app import celery_app as legacy_app


def test_celery_publishes_the_existing_job_message(monkeypatch: pytest.MonkeyPatch) -> None:
    send = Mock()
    monkeypatch.setattr(celery_app, "send_task", send)
    job_id = UUID(int=1)

    CeleryJobQueue().enqueue(job_id)

    assert legacy_app is celery_app
    celery_app.loader.import_default_modules()
    assert "jobs.run" in celery_app.tasks
    assert celery_app.conf.task_default_queue == "celery"
    send.assert_called_once_with(
        "jobs.run", args=(str(job_id),), ignore_result=True, retry_policy=RETRY
    )


def test_a_silent_redis_does_not_hold_up_the_api(monkeypatch: pytest.MonkeyPatch) -> None:
    answer = Event()
    sent: list[str] = []

    def silent(_name: str, args: tuple[str], **_: object) -> None:
        answer.wait(5)
        sent.append(args[0])
        if len(sent) == 1:
            raise OperationalError("no redis")  # logged; the next one is still tried

    monkeypatch.setattr(celery_app, "send_task", silent)
    queue = get_job_queue()
    started = time.perf_counter()
    for number in (1, 2):
        queue.enqueue(UUID(int=number))
    assert time.perf_counter() - started < 0.5 and not sent
    answer.set()
    _sender.submit(lambda: None).result(5)  # everything before it is done
    assert sent == [str(UUID(int=1)), str(UUID(int=2))]
