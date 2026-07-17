import hashlib
from collections.abc import Sequence

from rag_api.ingestion.cleaner import clean_text
from rag_api.ingestion.types import ChunkDraft, ParsedSection

_SEPARATORS = ("\n\n", "\n", "。", ".", " ")


def _find_boundary(text: str, start: int, maximum: int, overlap: int) -> int:
    if maximum >= len(text):
        return len(text)
    minimum = start + overlap + 1
    for separator in _SEPARATORS:
        position = text.rfind(separator, minimum, maximum)
        if position >= minimum:
            return position + len(separator)
    return maximum


def split_sections(
    sections: Sequence[ParsedSection],
    chunk_size: int = 800,
    overlap: int = 120,
) -> list[ChunkDraft]:
    if chunk_size < 1:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be between zero and chunk_size")

    chunks: list[ChunkDraft] = []
    for section in sections:
        start = 0
        while start < len(section.text):
            maximum = min(start + chunk_size, len(section.text))
            end = _find_boundary(section.text, start, maximum, overlap)
            content = section.text[start:end]
            if content:
                normalized = clean_text(content)
                chunks.append(
                    ChunkDraft(
                        content=content,
                        page_number=section.page_number,
                        section_title=section.section_title,
                        start_char=section.start_char + start,
                        end_char=section.start_char + end,
                        content_hash=hashlib.sha256(
                            normalized.encode("utf-8")
                        ).hexdigest(),
                    )
                )
            if end == len(section.text):
                break
            start = end - overlap
    return chunks
