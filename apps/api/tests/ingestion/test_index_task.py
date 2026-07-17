from __future__ import annotations

import os
from collections.abc import AsyncIterator, Callable, Sequence
from pathlib import Path
from uuid import UUID

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from rag_api.core.models import (
    Document,
    DocumentChunk,
    IngestionJob,
    KnowledgeBase,
    User,
)
from rag_api.ingestion.indexer import (
    TransientIngestionError,
    index_document_async,
)
from rag_api.ingestion.tasks import index_document
from rag_api.providers.fake import FakeEmbeddingProvider


class FailingEmbeddingProvider:
    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        del texts
        raise ConnectionError("temporary model outage")


@pytest_asyncio.fixture
async def session_factory(
    tmp_path: Path,
) -> AsyncIterator[
    tuple[async_sessionmaker[AsyncSession], UUID, Path]
]:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for ingestion integration tests")
    engine: AsyncEngine = create_async_engine(database_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE TABLE users CASCADE"))

    source = tmp_path / "source.txt"
    source.write_text("Private RAG keeps documents local. " * 80)
    async with factory() as session:
        user = User(email="worker@example.com", password_hash="hash")
        session.add(user)
        await session.flush()
        knowledge_base = KnowledgeBase(user_id=user.id, name="Worker")
        session.add(knowledge_base)
        await session.flush()
        document = Document(
            knowledge_base_id=knowledge_base.id,
            original_name="source.txt",
            storage_path=str(source),
            media_type="text/plain",
            size_bytes=source.stat().st_size,
            content_hash="document-hash",
            status="queued",
        )
        session.add(document)
        await session.flush()
        session.add(
            IngestionJob(
                document_id=document.id,
                stage="validating",
                progress=0,
            )
        )
        await session.commit()
        document_id = document.id

    yield factory, document_id, source
    await engine.dispose()


async def document_state(
    factory: async_sessionmaker[AsyncSession], document_id: UUID
) -> tuple[str, str, int, int]:
    async with factory() as session:
        document = await session.get(Document, document_id)
        assert document is not None
        job = await session.scalar(
            select(IngestionJob).where(IngestionJob.document_id == document_id)
        )
        assert job is not None
        chunk_count = await session.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
        )
        return document.status, job.stage, job.progress, int(chunk_count or 0)


@pytest.mark.asyncio
async def test_indexing_is_idempotent_and_updates_stages_in_order(
    session_factory: tuple[
        async_sessionmaker[AsyncSession], UUID, Path
    ],
) -> None:
    factory, document_id, _ = session_factory
    observed_stages: list[str] = []
    callback: Callable[[str], None] = observed_stages.append

    await index_document_async(
        document_id,
        embedding_provider=FakeEmbeddingProvider(dimensions=768),
        session_factory=factory,
        on_stage=callback,
    )
    first_state = await document_state(factory, document_id)
    await index_document_async(
        document_id,
        embedding_provider=FakeEmbeddingProvider(dimensions=768),
        session_factory=factory,
    )
    second_state = await document_state(factory, document_id)

    assert observed_stages == [
        "parsing",
        "chunking",
        "embedding",
        "indexing",
    ]
    assert first_state[0:3] == ("succeeded", "indexing", 100)
    assert first_state[3] > 0
    assert second_state == first_state


@pytest.mark.asyncio
async def test_transient_embedding_failure_cleans_chunks_and_raises_for_retry(
    session_factory: tuple[
        async_sessionmaker[AsyncSession], UUID, Path
    ],
) -> None:
    factory, document_id, _ = session_factory
    async with factory() as session:
        session.add(
            DocumentChunk(
                document_id=document_id,
                content="stale",
                page_number=None,
                section_title=None,
                start_char=0,
                end_char=5,
                content_hash="stale-hash",
                search_vector=func.to_tsvector("simple", "stale"),
                embedding=[0.0] * 768,
            )
        )
        await session.commit()

    with pytest.raises(TransientIngestionError):
        await index_document_async(
            document_id,
            embedding_provider=FailingEmbeddingProvider(),
            session_factory=factory,
        )

    status, _, _, chunk_count = await document_state(factory, document_id)
    assert status == "failed"
    assert chunk_count == 0


@pytest.mark.asyncio
async def test_empty_document_fails_without_retry_and_cleans_chunks(
    session_factory: tuple[
        async_sessionmaker[AsyncSession], UUID, Path
    ],
) -> None:
    factory, document_id, source = session_factory
    source.write_text("  \n")

    await index_document_async(
        document_id,
        embedding_provider=FakeEmbeddingProvider(dimensions=768),
        session_factory=factory,
    )

    status, _, _, chunk_count = await document_state(factory, document_id)
    assert status == "failed"
    assert chunk_count == 0


def test_celery_task_has_bounded_exponential_retry_policy() -> None:
    assert index_document.max_retries == 3
    assert index_document.retry_backoff is True
    assert index_document.retry_jitter is True
