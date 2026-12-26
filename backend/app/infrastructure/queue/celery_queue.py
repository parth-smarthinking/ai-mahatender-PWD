"""Publish committed job IDs to Celery."""

import logging
import uuid
from concurrent.futures import ThreadPoolExecutor

from app.modules.jobs.service import JobQueue

log = logging.getLogger(__name__)

# One more try, for a connection that Redis closed meanwhile. Then the dispatcher takes over.
RETRY = {"max_retries": 1, "interval_start": 0, "interval_step": 0, "interval_max": 0}
_sender = ThreadPoolExecutor(1, thread_name_prefix="publish")  # keeps the order


def publish(job_id: uuid.UUID) -> None:
    """Send the message. Raises if Redis can't be reached."""
    from app.infrastructure.queue.celery_app import JOB_TASK_NAME, celery_app

    celery_app.send_task(JOB_TASK_NAME, args=(str(job_id),), ignore_result=True, retry_policy=RETRY)


def _try_to_publish(job_id: uuid.UUID) -> None:
    """If Redis is down the job is not lost, so what the user did still succeeds: the message
    is sent later (app/modules/jobs/dispatch.py)."""
    try:
        publish(job_id)
    except Exception as exc:
        log.warning("job %s is saved but its message was not sent yet: %s", job_id, exc)


class CeleryJobQueue:
    def __init__(self, *, in_background: bool = False) -> None:
        """`in_background`: for the API. It serves everybody from one thread, and a Redis that
        does not answer would hold them all up."""
        self._in_background = in_background

    def enqueue(self, job_id: uuid.UUID) -> None:
        """Wake the worker for a saved job."""
        if self._in_background:
            _sender.submit(_try_to_publish, job_id)
        else:
            _try_to_publish(job_id)


def get_job_queue() -> JobQueue:
    """FastAPI dependency. Tests replace it with a queue that records job IDs."""
    return CeleryJobQueue(in_background=True)
