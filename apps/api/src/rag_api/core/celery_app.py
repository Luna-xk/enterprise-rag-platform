# mypy: disable-error-code="import-untyped"

from celery import Celery

from rag_api.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "rag_api",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["rag_api.ingestion.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
)
