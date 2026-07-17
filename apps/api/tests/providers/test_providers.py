import pytest

from rag_api.providers.fake import (
    FakeChatProvider,
    FakeEmbeddingProvider,
    FakeRerankProvider,
)
from rag_api.providers.protocols import ChatMessage


@pytest.mark.asyncio
async def test_fake_embedding_is_deterministic_and_has_requested_dimensions() -> None:
    provider = FakeEmbeddingProvider(dimensions=8)

    first = await provider.embed(["相同", "不同"])
    second = await provider.embed(["相同", "不同"])

    assert first == second
    assert len(first) == 2
    assert all(len(vector) == 8 for vector in first)
    assert first[0] != first[1]


@pytest.mark.asyncio
async def test_fake_chat_streams_chunks() -> None:
    provider = FakeChatProvider("答案", chunk_size=1)

    chunks = [
        chunk
        async for chunk in provider.stream(
            [ChatMessage(role="user", content="问题")]
        )
    ]

    assert chunks == ["答", "案"]


@pytest.mark.asyncio
async def test_fake_reranker_scores_passage_overlap() -> None:
    provider = FakeRerankProvider()

    scores = await provider.rerank(
        "private rag", ["private rag guide", "unrelated text"]
    )

    assert scores[0] > scores[1]
