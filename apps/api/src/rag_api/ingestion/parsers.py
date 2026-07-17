import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

from rag_api.ingestion.cleaner import clean_text
from rag_api.ingestion.types import ParsedSection


class EmptyDocumentError(ValueError):
    pass


class UnsupportedDocumentError(ValueError):
    pass


@dataclass(frozen=True)
class _RawSection:
    text: str
    page_number: int | None = None
    section_title: str | None = None


def _finalize(raw_sections: Iterable[_RawSection]) -> list[ParsedSection]:
    sections: list[ParsedSection] = []
    start_char = 0
    for raw in raw_sections:
        text = clean_text(raw.text)
        if not text:
            continue
        sections.append(
            ParsedSection(
                text=text,
                page_number=raw.page_number,
                section_title=raw.section_title,
                start_char=start_char,
            )
        )
        start_char += len(text) + 2
    if not sections:
        raise EmptyDocumentError("Document contains no extractable text")
    return sections


def _parse_pdf(path: Path) -> list[_RawSection]:
    return [
        _RawSection(text=page.extract_text() or "", page_number=index)
        for index, page in enumerate(PdfReader(path).pages, start=1)
    ]


def _parse_docx(path: Path) -> list[_RawSection]:
    sections: list[_RawSection] = []
    title: str | None = None
    buffer: list[str] = []
    for paragraph in DocxDocument(str(path)).paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style_name = paragraph.style.name if paragraph.style is not None else ""
        is_heading = style_name.lower().startswith("heading")
        if is_heading:
            if buffer:
                sections.append(
                    _RawSection(text="\n".join(buffer), section_title=title)
                )
            title = text
            buffer = [text]
        else:
            buffer.append(text)
    if buffer:
        sections.append(_RawSection(text="\n".join(buffer), section_title=title))
    return sections


_MARKDOWN_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*$")


def _parse_markdown(path: Path) -> list[_RawSection]:
    sections: list[_RawSection] = []
    title: str | None = None
    buffer: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        heading = _MARKDOWN_HEADING.match(line)
        if heading:
            if buffer:
                sections.append(
                    _RawSection(text="\n".join(buffer), section_title=title)
                )
            title = heading.group(1).strip()
            buffer = [title]
        else:
            if not line.strip() and buffer == [title]:
                continue
            buffer.append(line)
    if buffer:
        sections.append(_RawSection(text="\n".join(buffer), section_title=title))
    return sections


def parse_document(path: str | Path, media_type: str) -> list[ParsedSection]:
    document_path = Path(path)
    if media_type == "application/pdf":
        raw_sections = _parse_pdf(document_path)
    elif (
        media_type
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ):
        raw_sections = _parse_docx(document_path)
    elif media_type == "text/markdown":
        raw_sections = _parse_markdown(document_path)
    elif media_type == "text/plain":
        raw_sections = [_RawSection(document_path.read_text(encoding="utf-8"))]
    else:
        raise UnsupportedDocumentError(f"Unsupported media type: {media_type}")
    return _finalize(raw_sections)
