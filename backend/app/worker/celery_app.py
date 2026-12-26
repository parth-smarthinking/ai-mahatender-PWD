"""Keep the existing Celery CLI entry point available."""

from app.infrastructure.queue.celery_app import celery_app as celery_app
