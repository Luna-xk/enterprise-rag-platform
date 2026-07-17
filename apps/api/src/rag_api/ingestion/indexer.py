from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Literal
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from rag_api.core.config import get_settings
from rag_api.core.models import (
    Document,
    DocumentChunk,
    IngestionJob,
    KnowledgeBase,
    UserModelSettings,
)
from rag_api.ingestion.parsers import (
    EmptyDocumentError,
    UnsupportedDocumentError,
    parse_document,
)
from rag_api.ingestion.splitter import split_sections
from rag_api.ingestion.types import ChunkDraft, ParsedSection
from rag_api.providers.factory import build_provider_bundle
from rag_api.providers.protocols import EmbeddingProvider

logger = logging.getLogger("rag_api.worker")

PipelineMode = Literal["full", "parse", "chunk", "embed"]


class TransientIngestionError(RuntimeError):
    pass


class DocumentNotFoundError(ValueError):
    pass


async def _set_stage(
    factory: async_sessionmaker[AsyncSession],
    document_id: UUID,
    stage: str,
    progress: int,
    task_id: str | None,
    on_stage: Callable[[str], None] | None,
) -> None:
    async with factory() as session:
        document = await session.get(Document, document_id)
        job = await session.scalar(
            select(IngestionJob).where(IngestionJob.document_id == document_id)
        )
        if document is None or job is None:
            raise DocumentNotFoundError(str(document_id))
        document.status = "running"
        document.error_message = None
        job.stage = stage
        job.progress = progress
        job.error_message = None
        await session.commit()
    logger.info(
        "ingestion_stage",
        extra={
            "task_id": task_id,
            "document_id": str(document_id),
            "stage": stage,
        },
    )
    if on_stage is not None:
        on_stage(stage)


async def _mark_failed(
    factory: async_sessionmaker[AsyncSession],
    document_id: UUID,
    error: Exception,
    task_id: str | None,
) -> None:
    async with factory() as session:
        document = await session.get(Document, document_id)
        job = await session.scalar(
            select(IngestionJob).where(IngestionJob.document_id == document_id)
        )
        if document is not None:
            document.status = "failed"
            document.error_message = str(error)[:2000]
        if job is not None:
            job.error_message = str(error)[:2000]
        await session.commit()
    logger.exception(
        "ingestion_failed",
        extra={
            "task_id": task_id,
            "document_id": str(document_id),
            "stage": job.stage if job is not None else "unknown",
        },
    )


async def _load_document_context(
    factory: async_sessionmaker[AsyncSession], document_id: UUID
) -> tuple[Document, KnowledgeBase, UserModelSettings]:
    async with factory() as session:
        row = (
            await session.execute(
                select(Document, KnowledgeBase)
                .join(
                    KnowledgeBase,
                    KnowledgeBase.id == Document.knowledge_base_id,
                )
                .where(Document.id == document_id)
            )
        ).one_or_none()
        if row is None:
            raise DocumentNotFoundError(str(document_id))
        document, knowledge_base = row
        model_settings = await session.scalar(
            select(UserModelSettings).where(
                UserModelSettings.user_id == knowledge_base.user_id
            )
        )
        if model_settings is None:
            model_settings = UserModelSettings(user_id=knowledge_base.user_id)
            session.add(model_settings)
            await session.commit()
            await session.refresh(model_settings)
        return document, knowledge_base, model_settings


async def _save_parsed_text(
    factory: async_sessionmaker[AsyncSession],
    document_id: UUID,
    parsed_text: str,
) -> None:
    async with factory() as session:
        document = await session.get(Document, document_id)
        if document is None:
            raise DocumentNotFoundError(str(document_id))
        document.parsed_text = parsed_text
        await session.commit()


async def _write_chunks_with_embeddings(
    factory: async_sessionmaker[AsyncSession],
    document_id: UUID,
    chunks: list[ChunkDraft],
    embeddings: list[list[float]],
) -> None:
    if len(chunks) != len(embeddings):
        raise ValueError("Embedding count does not match chunk count")
    expected = get_settings().embedding_dimensions
    if any(len(vector) != expected for vector in embeddings):
        raise ValueError(f"Embedding vectors must have {expected} dimensions")

    async with factory() as session:
        await session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        )
        session.add_all(
            [
                DocumentChunk(
                    document_id=document_id,
                    content=chunk.content,
                    page_number=chunk.page_number,
                    section_title=chunk.section_title,
                    start_char=chunk.start_char,
                    end_char=chunk.end_char,
                    content_hash=chunk.content_hash,
                    search_vector=func.to_tsvector("simple", chunk.content),
                    embedding=embedding,
                )
                for chunk, embedding in zip(chunks, embeddings, strict=True)
            ]
        )
        document = await session.get(Document, document_id)
        job = await session.scalar(
            select(IngestionJob).where(IngestionJob.document_id == document_id)
        )
        if document is None or job is None:
            raise DocumentNotFoundError(str(document_id))
        document.status = "succeeded"
        document.error_message = None
        job.stage = "indexing"
        job.progress = 100
        job.error_message = None
        await session.commit()


async def _update_embeddings_only(
    factory: async_sessionmaker[AsyncSession],
    document_id: UUID,
    embeddings_by_id: dict[UUID, list[float]],
) -> None:
    expected = get_settings().embedding_dimensions
    if any(len(vector) != expected for vector in embeddings_by_id.values()):
        raise ValueError(f"Embedding vectors must have {expected} dimensions")

    async with factory() as session:
        for chunk_id, embedding in embeddings_by_id.items():
            await session.execute(
                update(DocumentChunk)
                .where(
                    DocumentChunk.id == chunk_id,
                    DocumentChunk.document_id == document_id,
                )
                .values(embedding=embedding)
            )
        document = await session.get(Document, document_id)
        job = await session.scalar(
            select(IngestionJob).where(IngestionJob.document_id == document_id)
        )
        if document is None or job is None:
            raise DocumentNotFoundError(str(document_id))
        document.status = "succeeded"
        document.error_message = None
        job.stage = "indexing"
        job.progress = 100
        job.error_message = None
        await session.commit()


def _sections_from_parsed_text(parsed_text: str) -> list[ParsedSection]:
    return [
        ParsedSection(
            text=parsed_text,
            page_number=None,
            section_title=None,
            start_char=0,
        )
    ]


async def index_document_async(
    document_id: UUID,
    *,
    mode: PipelineMode = "full",
    embedding_provider: EmbeddingProvider | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    task_id: str | None = None,
    on_stage: Callable[[str], None] | None = None,
) -> None:
    owned_engine: AsyncEngine | None = None
    factory = session_factory
    if factory is None:
        owned_engine = create_async_engine(
            get_settings().database_url,
            poolclass=NullPool,
        )
        factory = async_sessionmaker(owned_engine, expire_on_commit=False)

    try:
        document, knowledge_base, model_settings = await _load_document_context(
            factory, document_id
        )
        source_path = Path(document.storage_path)
        media_type = document.media_type
        chunk_size = knowledge_base.chunk_size
        overlap = knowledge_base.overlap

        provider = embedding_provider
        if provider is None and mode in {"full", "chunk", "embed"}:
            provider = build_provider_bundle(
                get_settings(), model_settings
            ).embedding

        if mode in {"full", "parse"}:
            await _set_stage(
                factory, document_id, "parsing", 10, task_id, on_stage
            )
            sections = parse_document(source_path, media_type)
            parsed_text = "\n\n".join(section.text for section in sections)
            await _save_parsed_text(factory, document_id, parsed_text)
            if mode == "parse":
                async with factory() as session:
                    doc = await session.get(Document, document_id)
                    job = await session.scalar(
                        select(IngestionJob).where(
                            IngestionJob.document_id == document_id
                        )
                    )
                    if doc is not None:
                        doc.status = "succeeded"
                        doc.error_message = None
                    if job is not None:
                        job.stage = "parsing"
                        job.progress = 100
                        job.error_message = None
                    await session.commit()
                return
        else:
            async with factory() as session:
                current = await session.get(Document, document_id)
                if current is None:
                    raise DocumentNotFoundError(str(document_id))
                if not current.parsed_text:
                    sections = parse_document(source_path, media_type)
                    parsed_text = "\n\n".join(section.text for section in sections)
                    current.parsed_text = parsed_text
                    await session.commit()
                else:
                    parsed_text = current.parsed_text
            sections = _sections_from_parsed_text(parsed_text)

        if mode in {"full", "chunk"}:
            await _set_stage(
                factory, document_id, "chunking", 35, task_id, on_stage
            )
            chunks = split_sections(
                sections, chunk_size=chunk_size, overlap=overlap
            )
            await _set_stage(
                factory, document_id, "embedding", 55, task_id, on_stage
            )
            assert provider is not None
            embeddings = await provider.embed([chunk.content for chunk in chunks])
            await _set_stage(
                factory, document_id, "indexing", 85, task_id, on_stage
            )
            await _write_chunks_with_embeddings(
                factory, document_id, chunks, embeddings
            )
            return

        if mode == "embed":
            await _set_stage(
                factory, document_id, "embedding", 55, task_id, on_stage
            )
            async with factory() as session:
                existing = list(
                    (
                        await session.scalars(
                            select(DocumentChunk)
                            .where(DocumentChunk.document_id == document_id)
                            .order_by(DocumentChunk.start_char)
                        )
                    ).all()
                )
            if not existing:
                raise ValueError("No segments to embed; run rechunk first")
            assert provider is not None
            vectors = await provider.embed([item.content for item in existing])
            await _set_stage(
                factory, document_id, "indexing", 85, task_id, on_stage
            )
            await _update_embeddings_only(
                factory,
                document_id,
                {
                    item.id: vector
                    for item, vector in zip(existing, vectors, strict=True)
                },
            )
    except (
        EmptyDocumentError,
        UnsupportedDocumentError,
        DocumentNotFoundError,
        FileNotFoundError,
        UnicodeError,
        ValueError,
    ) as error:
        await _mark_failed(factory, document_id, error, task_id)
    except Exception as error:
        await _mark_failed(factory, document_id, error, task_id)
        raise TransientIngestionError(str(error)) from error
    finally:
        if owned_engine is not None:
            await owned_engine.dispose()
