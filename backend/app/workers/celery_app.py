from celery import Celery
from celery.signals import worker_process_init

from app.ai.runtime import model_registry
from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.LOG_LEVEL)

celery_app = Celery(
    "lost_and_found_worker",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_always_eager=settings.CELERY_TASK_ALWAYS_EAGER,
)


@worker_process_init.connect
def init_worker_models(**_: object) -> None:
    """Load pretrained AI models once when the Celery worker process starts."""
    model_registry.initialize(fail_fast=False)
