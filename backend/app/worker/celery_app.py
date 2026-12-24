"""The Celery app: the worker process that runs background jobs.

Start it with `make worker` (on your machine) or the `worker` service in docker-compose.
Redis carries the messages; our `jobs` table holds the status, so Celery's own result
storage is switched off.
"""

from celery import Celery

from app.core.config import get_settings

celery_app = Celery("mahatender", broker=get_settings().redis_url, include=["app.worker.tasks"])
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],  # never unpickle messages: pickle can run arbitrary code
    task_ignore_result=True,
    # Acknowledge a message only after the task finishes, so a crash mid-job puts it back
    # on the queue (our runner then skips jobs that already finished).
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,  # long jobs: don't hoard messages another worker could take
    # Reading a big scan leaves much memory with the process: after such a job it is replaced,
    # so that eight of them can't fill the computer's memory (in KB).
    worker_max_memory_per_child=400_000,
    broker_connection_retry_on_startup=True,
    timezone="UTC",
)
