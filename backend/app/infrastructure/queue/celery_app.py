"""The Celery app: the worker process that runs background jobs.

Start it locally with `make worker` or the Windows command in the README.
Redis carries the messages; our `jobs` table holds the status, so Celery's own result
storage is switched off.
"""

import sys

from celery import Celery

from app.core.config import get_settings

settings = get_settings()
JOB_TASK_NAME = "jobs.run"
celery_app = Celery(
    "mahatender", broker=settings.redis_url, include=["app.infrastructure.queue.tasks"]
)
celery_app.conf.update(
    # Windows has no fork. Keep several slots so OCR can wait for queued extractions.
    worker_pool="threads" if sys.platform == "win32" else "prefork",
    worker_concurrency=settings.worker_concurrency,
    task_serializer="json",
    accept_content=["json"],  # never unpickle messages: pickle can run arbitrary code
    task_ignore_result=True,
    # Acknowledge a message only after the task finishes, so a crash mid-job puts it back
    # on the queue (our runner then skips jobs that already finished).
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,  # long jobs: don't hoard messages another worker could take
    # Recycle memory-heavy child processes in the prefork pool (KB).
    worker_max_memory_per_child=400_000,
    broker_connection_retry_on_startup=True,
    # Redis that doesn't answer must not hold up a request: the message is sent again later.
    broker_transport_options={"socket_connect_timeout": 5},
    timezone="UTC",
)
