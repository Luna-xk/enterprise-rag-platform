from __future__ import annotations

from collections.abc import Sequence

import tiktoken

from rag_api.retrieval.types import ContextBundle, RetrievedChunk

CHUNK_SEPARATOR = "\n\n---\n\n"
UNKNOWN_MODEL_CHARS_PER_TOKEN = 4


def count_tokens(text: str, model: str) -> int:
    if not text:
        return 0
    try:
        encoding = tiktoken.encoding_for_model(model)
    except KeyError:
        return max(1, (len(text) + UNKNOWN_MODEL_CHARS_PER_TOKEN - 1) // UNKNOWN_MODEL_CHARS_PER_TOKEN)
    return len(encoding.encode(text))


def build_context(
    chunks: Sequence[RetrievedChunk],
    *,
    max_tokens: int,
    model: str,
) -> ContextBundle:
    if max_tokens <= 0:
        return ContextBundle(chunks=[], text="", token_count=0)

    selected: list[RetrievedChunk] = []
    parts: list[str] = []

    for item in sorted(chunks, key=lambda chunk: chunk.score, reverse=True):
        candidate_parts = [*parts, item.content] if parts else [item.content]
        candidate_text = CHUNK_SEPARATOR.join(candidate_parts)
        candidate_tokens = count_tokens(candidate_text, model)
        if candidate_tokens <= max_tokens:
            selected.append(item)
            parts = candidate_parts

    text = CHUNK_SEPARATOR.join(parts)
    return ContextBundle(
        chunks=selected,
        text=text,
        token_count=count_tokens(text, model),
    )
