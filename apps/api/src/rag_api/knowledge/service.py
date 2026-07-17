from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from rag_api.core.models import (
    Document,
    IngestionJob,
    KnowledgeBase,
)


async def assert_knowledge_base_owner(
    session: AsyncSession, user_id: UUID, knowledge_base_id: UUID
) -> KnowledgeBase:
    knowledge_base = await session.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.id == knowledge_base_id,
            KnowledgeBase.user_id == user_id,
        )
    )
    if knowledge_base is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return knowledge_base


async def assert_knowledge_base_accessible(
    session: AsyncSession, user_id: UUID, knowledge_base_id: UUID
) -> KnowledgeBase:
    knowledge_base = await session.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.id == knowledge_base_id,
            or_(
                KnowledgeBase.user_id == user_id,
                KnowledgeBase.is_public.is_(True),
            ),
        )
    )
    if knowledge_base is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return knowledge_base


async def get_owned_document(
    session: AsyncSession, user_id: UUID, document_id: UUID
) -> tuple[Document, IngestionJob]:
    row = (
        await session.execute(
            select(Document, IngestionJob)
            .join(
                KnowledgeBase,
                KnowledgeBase.id == Document.knowledge_base_id,
            )
            .join(IngestionJob, IngestionJob.document_id == Document.id)
            .where(
                Document.id == document_id,
                KnowledgeBase.user_id == user_id,
            )
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return row[0], row[1]


async def get_owned_job(
    session: AsyncSession, user_id: UUID, job_id: UUID
) -> tuple[IngestionJob, Document]:
    row = (
        await session.execute(
            select(IngestionJob, Document)
            .join(Document, Document.id == IngestionJob.document_id)
            .join(
                KnowledgeBase,
                KnowledgeBase.id == Document.knowledge_base_id,
            )
            .where(
                IngestionJob.id == job_id,
                KnowledgeBase.user_id == user_id,
            )
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return row[0], row[1]
