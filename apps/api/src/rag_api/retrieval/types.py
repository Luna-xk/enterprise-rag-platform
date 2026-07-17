from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class ScoredChunk:
    chunk_id: str
    score: float


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: UUID
    document_id: UUID
    document_name: str
    content: str
    page_number: int | None
    section_title: str | None
    start_char: int
    end_char: int
    score: float
    source: str = "rrf"


@dataclass(frozen=True)
class ContextBundle:
    chunks: list[RetrievedChunk]
    text: str
    token_count: int
