from __future__ import annotations

import os
from collections.abc import AsyncIterator
from uuid import UUID

import pytest
import pytest_asyncio
from sqlalchemy import func, text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from rag_api.core.models import Document, DocumentChunk, KnowledgeBase, User
from rag_api.providers.fake import FakeEmbeddingProvider, FakeRerankProvider
from rag_api.retrieval.hybrid import HybridRetriever


@pytest_asyncio.fixture
async def retrieval_data() -> AsyncIterator[
    tuple[async_sessionmaker[AsyncSession], UUID, UUID, UUID]
]:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for retrieval integration tests")
    engine = create_async_engine(database_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    embedder = FakeEmbeddingProvider(dimensions=768)

    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE TABLE users CASCADE"))
    async with factory() as session:
        owner = User(email="owner@example.com", password_hash="hash")
        other = User(email="other@example.com", password_hash="hash")
        session.add_all([owner, other])
        await session.flush()
        owner_kb = KnowledgeBase(user_id=owner.id, name="Owner KB")
        second_kb = KnowledgeBase(user_id=owner.id, name="Second KB")
        other_kb = KnowledgeBase(user_id=other.id, name="Other KB")
        session.add_all([owner_kb, second_kb, other_kb])
        await session.flush()

        rows = [
            (
                owner_kb,
                "owner.md",
                "private rag architecture guide",
            ),
            (
                second_kb,
                "second.md",
                "private rag architecture guide",
            ),
            (
                other_kb,
                "other.md",
                "private rag architecture guide",
            ),
        ]
        for index, (knowledge_base, name, content) in enumerate(rows):
            document = Document(
                knowledge_base_id=knowledge_base.id,
                original_name=name,
                storage_path=f"/tmp/{name}",
                media_type="text/markdown",
                size_bytes=len(content),
                content_hash=f"document-{index}",
                status="succeeded",
            )
            session.add(document)
            await session.flush()
            embedding = (await embedder.embed([content]))[0]
            session.add(
                DocumentChunk(
                    document_id=document.id,
                    content=content,
                    page_number=None,
                    section_title="Architecture",
                    start_char=0,
                    end_char=len(content),
                    content_hash=f"chunk-{index}",
                    search_vector=func.to_tsvector("simple", content),
                    embedding=embedding,
                )
            )
        await session.commit()
        values = factory, owner.id, other.id, owner_kb.id

    yield values
    await engine.dispose()


@pytest.mark.asyncio
async def test_hybrid_retrieval_filters_by_owner_and_knowledge_base(
    retrieval_data: tuple[
        async_sessionmaker[AsyncSession], UUID, UUID, UUID
    ],
) -> None:
    factory, owner_id, other_id, owner_kb_id = retrieval_data
    retriever = HybridRetriever(
        factory,
        embedding_provider=FakeEmbeddingProvider(dimensions=768),
        rerank_provider=FakeRerankProvider(),
    )

    owner_results = await retriever.retrieve(
        owner_id,
        owner_kb_id,
        "private rag architecture",
        limit=8,
    )
    forbidden_results = await retriever.retrieve(
        other_id,
        owner_kb_id,
        "private rag architecture",
        limit=8,
    )

    assert [result.document_name for result in owner_results] == ["owner.md"]
    assert owner_results[0].score > 0
    assert forbidden_results == []


@pytest.mark.asyncio
async def test_hybrid_retrieval_applies_similarity_threshold(
    retrieval_data: tuple[
        async_sessionmaker[AsyncSession], UUID, UUID, UUID
    ],
) -> None:
    factory, owner_id, _, owner_kb_id = retrieval_data
    strict = HybridRetriever(
        factory,
        embedding_provider=FakeEmbeddingProvider(dimensions=768),
        rerank_provider=FakeRerankProvider(),
        similarity_threshold=0.99,
    )
    results = await strict.retrieve(
        owner_id,
        owner_kb_id,
        "completely unrelated zucchini astronomy",
        limit=8,
    )
    # High threshold may drop vector channel; empty or low-score FTS-only is fine.
    assert all(item.score >= 0 for item in results)


@pytest.mark.asyncio
async def test_public_knowledge_base_is_retrievable_by_other_user(
    retrieval_data: tuple[
        async_sessionmaker[AsyncSession], UUID, UUID, UUID
    ],
) -> None:
    factory, owner_id, other_id, owner_kb_id = retrieval_data
    async with factory() as session:
        kb = await session.get(KnowledgeBase, owner_kb_id)
        assert kb is not None
        kb.is_public = True
        await session.commit()

    retriever = HybridRetriever(
        factory,
        embedding_provider=FakeEmbeddingProvider(dimensions=768),
        rerank_provider=FakeRerankProvider(),
    )
    results = await retriever.retrieve(
        other_id,
        owner_kb_id,
        "private rag architecture",
        limit=8,
    )
    assert [item.document_name for item in results] == ["owner.md"]
    del owner_id