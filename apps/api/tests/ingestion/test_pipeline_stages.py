from __future__ import annotations

import os
from collections.abc import AsyncIterator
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
from rag_api.ingestion.indexer import index_document_async
from rag_api.providers.fake import FakeEmbeddingProvider


@pytest_asyncio.fixture
async def pipeline_factory(
    tmp_path: Path,
) -> AsyncIterator[tuple[async_sessionmaker[AsyncSession], UUID, UUID]]:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for ingestion integration tests")
    engine: AsyncEngine = create_async_engine(database_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE TABLE users CASCADE"))

    source = tmp_path / "pipeline.txt"
    source.write_text(("Alpha beta gamma delta. " * 40) + ("Epsilon zeta. " * 40))
    async with factory() as session:
        user = User(email="pipeline@example.com", password_hash="hash")
        session.add(user)
        await session.flush()
        knowledge_base = KnowledgeBase(
            user_id=user.id,
            name="Pipeline",
            chunk_size=120,
            overlap=20,
        )
        session.add(knowledge_base)
        await session.flush()
        document = Document(
            knowledge_base_id=knowledge_base.id,
            original_name="pipeline.txt",
            storage_path=str(source),
            media_type="text/plain",
            size_bytes=source.stat().st_size,
            content_hash="pipeline-hash",
            status="queued",
        )
        session.add(document)
        await session.flush()
        session.add(
            IngestionJob(document_id=document.id, stage="validating", progress=0)
        )
        await session.commit()
        document_id = document.id
        knowledge_base_id = knowledge_base.id

    yield factory, document_id, knowledge_base_id
    await engine.dispose()


@pytest.mark.asyncio
async def test_parse_mode_saves_parsed_text_without_chunks(
    pipeline_factory: tuple[async_sessionmaker[AsyncSession], UUID, UUID],
) -> None:
    factory, document_id, _ = pipeline_factory
    await index_document_async(
        document_id,
        mode="parse",
        session_factory=factory,
    )
    async with factory() as session:
        document = await session.get(Document, document_id)
        assert document is not None
        assert document.parsed_text
        assert "Alpha" in document.parsed_text
        chunk_count = await session.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
        )
        assert int(chunk_count or 0) == 0


@pytest.mark.asyncio
async def test_rechunk_uses_knowledge_base_chunk_settings(
    pipeline_factory: tuple[async_sessionmaker[AsyncSession], UUID, UUID],
) -> None:
    factory, document_id, knowledge_base_id = pipeline_factory
    await index_document_async(
        document_id,
        mode="full",
        embedding_provider=FakeEmbeddingProvider(dimensions=768),
        session_factory=factory,
    )
    async with factory() as session:
        first_count = await session.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
        )
        kb = await session.get(KnowledgeBase, knowledge_base_id)
        assert kb is not None
        kb.chunk_size = 60
        kb.overlap = 10
        await session.commit()

    await index_document_async(
        document_id,
        mode="chunk",
        embedding_provider=FakeEmbeddingProvider(dimensions=768),
        session_factory=factory,
    )
    async with factory() as session:
        second_count = await session.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
        )
        chunks = list(
            (
                await session.scalars(
                    select(DocumentChunk).where(
                        DocumentChunk.document_id == document_id
                    )
                )
            ).all()
        )
    assert int(first_count or 0) > 0
    assert int(second_count or 0) > int(first_count or 0)
    assert all(chunk.embedding is not None for chunk in chunks)


@pytest.mark.asyncio
async def test_reembed_is_idempotent(
    pipeline_factory: tuple[async_sessionmaker[AsyncSession], UUID, UUID],
) -> None:
    factory, document_id, _ = pipeline_factory
    provider = FakeEmbeddingProvider(dimensions=768)
    await index_document_async(
        document_id,
        mode="full",
        embedding_provider=provider,
        session_factory=factory,
    )
    async with factory() as session:
        before = list(
            (
                await session.scalars(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_id == document_id)
                    .order_by(DocumentChunk.start_char)
                )
            ).all()
        )
        before_ids = [chunk.id for chunk in before]
        before_count = len(before)

    await index_document_async(
        document_id,
        mode="embed",
        embedding_provider=provider,
        session_factory=factory,
    )
    async with factory() as session:
        after = list(
            (
                await session.scalars(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_id == document_id)
                    .order_by(DocumentChunk.start_char)
                )
            ).all()
        )
    assert len(after) == before_count
    assert [chunk.id for chunk in after] == before_ids
    assert all(chunk.embedding is not None for chunk in after)
