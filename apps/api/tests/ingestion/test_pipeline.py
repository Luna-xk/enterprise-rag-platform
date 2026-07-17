from pathlib import Path

import pytest

from rag_api.ingestion.cleaner import clean_text
from rag_api.ingestion.parsers import EmptyDocumentError, parse_document
from rag_api.ingestion.splitter import split_sections
from rag_api.ingestion.types import ParsedSection

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_pdf_preserves_page_numbers() -> None:
    sections = parse_document(FIXTURES / "sample.pdf", "application/pdf")

    assert [(section.page_number, section.text) for section in sections] == [
        (1, "First PDF page."),
        (2, "Second PDF page."),
    ]
    assert sections[0].start_char == 0
    assert sections[1].start_char == len(sections[0].text) + 2


def test_parse_docx_preserves_heading() -> None:
    sections = parse_document(
        FIXTURES / "sample.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    assert len(sections) == 1
    assert sections[0].section_title == "Install Guide"
    assert sections[0].text == "Install Guide\nRun the installer."


def test_parse_markdown_preserves_headings() -> None:
    sections = parse_document(FIXTURES / "sample.md", "text/markdown")

    assert [section.section_title for section in sections] == [
        "Private RAG",
        "Search",
    ]
    assert sections[0].text == "Private RAG\nUse local documents."
    assert sections[1].text == "Search\nRetrieve relevant chunks."


def test_parse_plain_text() -> None:
    sections = parse_document(FIXTURES / "sample.txt", "text/plain")

    assert sections == [
        ParsedSection(
            text="First line.\n\nSecond line.",
            page_number=None,
            section_title=None,
            start_char=0,
        )
    ]


def test_clean_text_normalizes_whitespace_without_losing_paragraphs() -> None:
    assert clean_text("  first\t value \r\n\r\n\r\n second   value  ") == (
        "first value\n\nsecond value"
    )


def test_splitter_respects_size_overlap_offsets_and_hashes() -> None:
    text = ("alpha " * 100) + "\n\n" + ("beta " * 100)
    section = ParsedSection(
        text=text,
        page_number=3,
        section_title="Long",
        start_char=25,
    )

    chunks = split_sections([section], chunk_size=800, overlap=120)

    assert len(chunks) >= 2
    assert all(len(chunk.content) <= 800 for chunk in chunks)
    assert all(chunk.page_number == 3 for chunk in chunks)
    assert all(chunk.section_title == "Long" for chunk in chunks)
    for chunk in chunks:
        local_start = chunk.start_char - section.start_char
        local_end = chunk.end_char - section.start_char
        assert text[local_start:local_end] == chunk.content
        assert len(chunk.content_hash) == 64
    for previous, current in zip(chunks, chunks[1:], strict=False):
        overlap_size = previous.end_char - current.start_char
        assert overlap_size == 120
        assert previous.content[-120:] == current.content[:120]


def test_empty_document_raises_clear_error() -> None:
    with pytest.raises(EmptyDocumentError):
        parse_document(FIXTURES / "empty.txt", "text/plain")
