"""Celery application factory for remixX."""

from celery import Celery

from src.core.config import settings


def make_celery() -> Celery:
    app = Celery(
        "remixx",
        broker=settings.REDIS_URL,
        backend=settings.REDIS_URL,
        include=["src.workers.tasks"],
    )
    app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        # Prevent tasks from being silently lost on broker restart
        task_acks_late=True,
        worker_prefetch_multiplier=1,
    )
    return app


celery_app = make_celery()
