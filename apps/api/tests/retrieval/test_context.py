from uuid import uuid4

from rag_api.retrieval.context import build_context
from rag_api.retrieval.types import RetrievedChunk


def chunk(content: str, score: float) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid4(),
        document_id=uuid4(),
        document_name="guide.md",
        content=content,
        page_number=None,
        section_title="Guide",
        start_char=0,
        end_char=len(content),
        score=score,
    )


def test_context_keeps_complete_chunks_and_respects_budget() -> None:
    first = chunk("first evidence", 1.0)
    oversized = chunk("x" * 500, 0.9)
    third = chunk("third evidence", 0.8)

    bundle = build_context(
        [first, oversized, third],
        max_tokens=100,
        model="unknown-local-model",
    )

    assert bundle.chunks == [first, third]
    assert first.content in bundle.text
    assert third.content in bundle.text
    assert oversized.content not in bundle.text
    assert bundle.token_count <= 100


def test_context_never_truncates_a_citation_chunk() -> None:
    evidence = chunk("complete citation text", 1.0)

    bundle = build_context(
        [evidence],
        max_tokens=5,
        model="unknown-local-model",
    )

    assert bundle.chunks == []
    assert bundle.text == ""
