# mypy: disable-error-code="import-untyped,misc,untyped-decorator"

# mypy: disable-error-code="import-untyped,misc,untyped-decorator"

# mypy: disable-error-code="import-untyped,misc,untyped-decorator"

# mypy: disable-error-code="import-untyped,misc,untyped-decorator"

# mypy: disable-error-code="import-untyped,misc,untyped-decorator"

# mypy: disable-error-code="import-untyped,misc,untyped-decorator"

# mypy: disable-error-code="import-untyped,misc,untyped-decorator"

import asyncio
from uuid import UUID

from celery import Task

from rag_api.core.celery_app import celery_app
from rag_api.ingestion.indexer import (
    TransientIngestionError,
    index_document_async,
)


class IngestionTask(Task):
    autoretry_for = (TransientIngestionError,)
    max_retries = 3
    retry_backoff = True
    retry_backoff_max = 600
    retry_jitter = True


@celery_app.task(
    bind=True,
    base=IngestionTask,
    name="rag_api.ingestion.index_document",
)
def index_document(self: Task, document_id: str) -> None:
    asyncio.run(
        index_document_async(
            UUID(document_id),
            task_id=self.request.id,
        )
    )


def enqueue_document(document_id: UUID) -> str:
    result = index_document.delay(str(document_id))
    return str(result.id)
