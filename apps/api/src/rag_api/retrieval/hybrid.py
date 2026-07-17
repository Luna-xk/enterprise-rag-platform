from __future__ import annotations

import asyncio
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rag_api.core.models import Document, DocumentChunk, KnowledgeBase
from rag_api.providers.protocols import EmbeddingProvider, RerankProvider
from rag_api.retrieval.types import RetrievedChunk, ScoredChunk

DEFAULT_FTS_TOP_K = 30
DEFAULT_VECTOR_TOP_K = 30
DEFAULT_FUSION_TOP_K = 12
RRF_K = 60


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[str]],
    *,
    k: int = RRF_K,
) -> list[ScoredChunk]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + (1.0 / (k + rank))

    return sorted(
        (ScoredChunk(chunk_id=chunk_id, score=score) for chunk_id, score in scores.items()),
        key=lambda item: (-item.score, item.chunk_id),
    )


class HybridRetriever:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        embedding_provider: EmbeddingProvider,
        rerank_provider: RerankProvider,
        rerank_enabled: bool = False,
        fts_top_k: int = DEFAULT_FTS_TOP_K,
        vector_top_k: int = DEFAULT_VECTOR_TOP_K,
        fusion_top_k: int = DEFAULT_FUSION_TOP_K,
    ) -> None:
        self._session_factory = session_factory
        self._embedding_provider = embedding_provider
        self._rerank_provider = rerank_provider
        self._rerank_enabled = rerank_enabled
        self._fts_top_k = fts_top_k
        self._vector_top_k = vector_top_k
        self._fusion_top_k = fusion_top_k

    async def retrieve(
        self,
        user_id: UUID,
        knowledge_base_id: UUID,
        query: str,
        *,
        limit: int = 8,
    ) -> list[RetrievedChunk]:
        query_text = query.strip()
        if not query_text:
            return []

        async with self._session_factory() as session:
            if not await self._user_owns_knowledge_base(
                session, user_id, knowledge_base_id
            ):
                return []

            fts_ids, vector_ids = await asyncio.gather(
                self._fts_recall(session, user_id, knowledge_base_id, query_text),
                self._vector_recall(
                    session, user_id, knowledge_base_id, query_text
                ),
            )

        fused = reciprocal_rank_fusion([fts_ids, vector_ids])[: self._fusion_top_k]
        if not fused:
            return []

        chunk_map = await self._load_chunks(
            user_id,
            knowledge_base_id,
            [UUID(item.chunk_id) for item in fused],
        )
        ordered: list[RetrievedChunk] = []
        for item in fused:
            chunk_id = UUID(item.chunk_id)
            loaded = chunk_map.get(chunk_id)
            if loaded is None:
                continue
            ordered.append(
                RetrievedChunk(
                    chunk_id=loaded.chunk_id,
                    document_id=loaded.document_id,
                    document_name=loaded.document_name,
                    content=loaded.content,
                    page_number=loaded.page_number,
                    section_title=loaded.section_title,
                    start_char=loaded.start_char,
                    end_char=loaded.end_char,
                    score=item.score,
                )
            )
        if not ordered:
            return []

        if self._rerank_enabled:
            scores = await self._rerank_provider.rerank(
                query_text,
                [item.content for item in ordered],
            )
            ordered = sorted(
                (
                    RetrievedChunk(
                        chunk_id=item.chunk_id,
                        document_id=item.document_id,
                        document_name=item.document_name,
                        content=item.content,
                        page_number=item.page_number,
                        section_title=item.section_title,
                        start_char=item.start_char,
                        end_char=item.end_char,
                        score=score,
                    )
                    for item, score in zip(ordered, scores, strict=True)
                ),
                key=lambda item: item.score,
                reverse=True,
            )

        return ordered[:limit]

    async def _user_owns_knowledge_base(
        self,
        session: AsyncSession,
        user_id: UUID,
        knowledge_base_id: UUID,
    ) -> bool:
        result = await session.execute(
            select(KnowledgeBase.id).where(
                KnowledgeBase.id == knowledge_base_id,
                KnowledgeBase.user_id == user_id,
            )
        )
        return result.scalar_one_or_none() is not None

    async def _fts_recall(
        self,
        session: AsyncSession,
        user_id: UUID,
        knowledge_base_id: UUID,
        query: str,
    ) -> list[str]:
        tsquery = func.websearch_to_tsquery("simple", query)
        rank = func.ts_rank_cd(DocumentChunk.search_vector, tsquery).label("rank")
        statement = (
            select(DocumentChunk.id, rank)
            .join(Document, DocumentChunk.document_id == Document.id)
            .join(KnowledgeBase, Document.knowledge_base_id == KnowledgeBase.id)
            .where(
                KnowledgeBase.user_id == user_id,
                Document.knowledge_base_id == knowledge_base_id,
                Document.status == "succeeded",
                DocumentChunk.search_vector.op("@@")(tsquery),
            )
            .order_by(rank.desc())
            .limit(self._fts_top_k)
        )
        rows = (await session.execute(statement)).all()
        return [str(row[0]) for row in rows]

    async def _vector_recall(
        self,
        session: AsyncSession,
        user_id: UUID,
        knowledge_base_id: UUID,
        query: str,
    ) -> list[str]:
        query_embedding = (await self._embedding_provider.embed([query]))[0]
        distance = DocumentChunk.embedding.cosine_distance(query_embedding).label(
            "distance"
        )
        statement = (
            select(DocumentChunk.id, distance)
            .join(Document, DocumentChunk.document_id == Document.id)
            .join(KnowledgeBase, Document.knowledge_base_id == KnowledgeBase.id)
            .where(
                KnowledgeBase.user_id == user_id,
                Document.knowledge_base_id == knowledge_base_id,
                Document.status == "succeeded",
            )
            .order_by(distance.asc())
            .limit(self._vector_top_k)
        )
        rows = (await session.execute(statement)).all()
        return [str(row[0]) for row in rows]

    async def _load_chunks(
        self,
        user_id: UUID,
        knowledge_base_id: UUID,
        chunk_ids: Sequence[UUID],
    ) -> dict[UUID, RetrievedChunk]:
        if not chunk_ids:
            return {}

        async with self._session_factory() as session:
            statement = (
                select(
                    DocumentChunk,
                    Document.original_name,
                )
                .join(Document, DocumentChunk.document_id == Document.id)
                .join(KnowledgeBase, Document.knowledge_base_id == KnowledgeBase.id)
                .where(
                    KnowledgeBase.user_id == user_id,
                    Document.knowledge_base_id == knowledge_base_id,
                    Document.status == "succeeded",
                    DocumentChunk.id.in_(chunk_ids),
                )
            )
            rows = (await session.execute(statement)).all()

        output: dict[UUID, RetrievedChunk] = {}
        for chunk, document_name in rows:
            output[chunk.id] = RetrievedChunk(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                document_name=document_name,
                content=chunk.content,
                page_number=chunk.page_number,
                section_title=chunk.section_title,
                start_char=chunk.start_char,
                end_char=chunk.end_char,
                score=0.0,
            )
        return output
