from dataclasses import dataclass


@dataclass(frozen=True)
class ParsedSection:
    text: str
    page_number: int | None
    section_title: str | None
    start_char: int


@dataclass(frozen=True)
class ChunkDraft:
    content: str
    page_number: int | None
    section_title: str | None
    start_char: int
    end_char: int
    content_hash: str
