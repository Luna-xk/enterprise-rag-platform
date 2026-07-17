from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rag_api.auth.router import get_current_user
from rag_api.core.config import Settings, get_settings
from rag_api.core.database import get_async_session_factory, get_session
from rag_api.core.models import User, UserModelSettings
from rag_api.providers.factory import build_provider_bundle
from rag_api.retrieval.hybrid import HybridRetriever

router = APIRouter(prefix="/api/retrieval", tags=["retrieval"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
CurrentUser = Annotated[User, Depends(get_current_user)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]


class RetrievalDebugRequest(BaseModel):
    knowledge_base_id: UUID
    query: str = Field(min_length=1, max_length=2000)
    final_top_k: int | None = Field(default=None, ge=1, le=50)
    similarity_threshold: float | None = Field(default=None, ge=0.0, le=1.0)


class RetrievalHit(BaseModel):
    chunk_id: UUID
    document_id: UUID
    document_name: str
    locator: str
    content_preview: str
    score: float
    source: Literal["fts", "vector", "rrf"]


class RetrievalDebugResponse(BaseModel):
    query: str
    final_top_k: int
    similarity_threshold: float
    hits: list[RetrievalHit]


def _locator(page_number: int | None, section_title: str | None) -> str:
    if page_number is not None:
        return f"第 {page_number} 页"
    if section_title:
        return section_title
    return "正文"


@router.post("/debug", response_model=RetrievalDebugResponse)
async def retrieval_debug(
    payload: RetrievalDebugRequest,
    session: SessionDependency,
    current_user: CurrentUser,
    settings: SettingsDependency,
) -> RetrievalDebugResponse:
    model_settings = await session.scalar(
        select(UserModelSettings).where(UserModelSettings.user_id == current_user.id)
    )
    if model_settings is None:
        model_settings = UserModelSettings(user_id=current_user.id)
        session.add(model_settings)
        await session.commit()

    final_top_k = payload.final_top_k or model_settings.final_top_k
    threshold = (
        payload.similarity_threshold
        if payload.similarity_threshold is not None
        else model_settings.similarity_threshold
    )
    providers = build_provider_bundle(settings, model_settings)
    retriever = HybridRetriever(
        get_async_session_factory(),
        embedding_provider=providers.embedding,
        rerank_provider=providers.rerank,
        rerank_enabled=model_settings.rerank_enabled,
        fts_top_k=model_settings.fts_top_k,
        vector_top_k=model_settings.vector_top_k,
        fusion_top_k=min(final_top_k + 4, 12),
        similarity_threshold=threshold,
    )
    hits = await retriever.retrieve_debug(
        current_user.id,
        payload.knowledge_base_id,
        payload.query,
        limit=final_top_k,
    )
    return RetrievalDebugResponse(
        query=payload.query,
        final_top_k=final_top_k,
        similarity_threshold=threshold,
        hits=[
            RetrievalHit(
                chunk_id=item.chunk_id,
                document_id=item.document_id,
                document_name=item.document_name,
                locator=_locator(item.page_number, item.section_title),
                content_preview=item.content[:280],
                score=item.score,
                source=item.source,  # type: ignore[arg-type]
            )
            for item in hits
        ],
    )
