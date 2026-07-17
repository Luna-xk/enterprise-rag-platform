from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable
from uuid import UUID, uuid4

from fastapi import HTTPException, Request
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rag_api.chat.prompts import (
    NO_CONTEXT_REPLY,
    build_chat_messages,
    rewrite_retrieval_query,
)
from rag_api.chat.schemas import CitationPublic
from rag_api.core.config import Settings
from rag_api.core.models import (
    Conversation,
    KnowledgeBase,
    Message,
    MessageCitation,
    User,
    UserModelSettings,
)
from rag_api.providers.factory import build_provider_bundle
from rag_api.providers.protocols import ChatMessage, ProviderBundle
from rag_api.retrieval.context import build_context
from rag_api.retrieval.hybrid import HybridRetriever
from rag_api.retrieval.types import RetrievedChunk


def format_locator(page_number: int | None, section_title: str | None) -> str:
    if page_number is not None:
        return f"第 {page_number} 页"
    if section_title:
        return section_title
    return "正文"


def format_sse(event: str, payload: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def chunk_to_citation(chunk: RetrievedChunk) -> CitationPublic:
    return CitationPublic(
        document_name=chunk.document_name,
        locator=format_locator(chunk.page_number, chunk.section_title),
        quoted_text=chunk.content,
        chunk_id=chunk.chunk_id,
    )


class ChatService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        *,
        provider_factory: Callable[
            [Settings, UserModelSettings], ProviderBundle
        ] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._provider_factory = provider_factory or build_provider_bundle

    async def get_owned_conversation(
        self, session: AsyncSession, user_id: UUID, conversation_id: UUID
    ) -> Conversation:
        conversation = await session.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
            )
        )
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        return conversation

    async def stream_answer(
        self,
        *,
        user: User,
        conversation_id: UUID,
        question: str,
        request: Request,
    ) -> AsyncIterator[str]:
        async with self._session_factory() as session:
            model_settings = await self._get_model_settings(session, user.id)
            history = await self._load_history(session, conversation_id)
            knowledge_base_id = (
                await session.scalar(
                    select(Conversation.knowledge_base_id).where(
                        Conversation.id == conversation_id
                    )
                )
            )
            assert knowledge_base_id is not None
            chat_model = model_settings.chat_model

        assistant_message_id = uuid4()
        yield format_sse("meta", {"message_id": str(assistant_message_id)})

        async with self._session_factory() as session:
            user_message = Message(
                conversation_id=conversation_id,
                role="user",
                content=question,
            )
            session.add(user_message)
            await session.commit()

            providers = self._provider_factory(self._settings, model_settings)
            retriever = HybridRetriever(
                self._session_factory,
                embedding_provider=providers.embedding,
                rerank_provider=providers.rerank,
                rerank_enabled=model_settings.rerank_enabled,
                fts_top_k=model_settings.fts_top_k,
                vector_top_k=model_settings.vector_top_k,
                fusion_top_k=min(model_settings.final_top_k + 4, 12),
                similarity_threshold=model_settings.similarity_threshold,
            )
            retrieval_query = rewrite_retrieval_query(question, history)
            chunks = await retriever.retrieve(
                user.id,
                knowledge_base_id,
                retrieval_query,
                limit=model_settings.final_top_k,
            )

            if not chunks:
                async for event in self._emit_fixed_reply(
                    session,
                    conversation_id,
                    assistant_message_id,
                    NO_CONTEXT_REPLY,
                    [],
                    chat_model,
                    request,
                ):
                    yield event
                return

            context = build_context(
                chunks,
                max_tokens=self._settings.chat_context_token_budget,
                model=chat_model,
            )
            messages = build_chat_messages(
                context_text=context.text,
                question=question,
                history=history,
            )

        answer_parts: list[str] = []
        try:
            async for token in providers.chat.stream(messages):
                if await request.is_disconnected():
                    return
                answer_parts.append(token)
                yield format_sse("token", {"text": token})
        except Exception:
            yield format_sse(
                "error",
                {"code": "model_unavailable", "message": "模型服务暂时不可用"},
            )
            return

        if await request.is_disconnected():
            return

        citations = [chunk_to_citation(chunk) for chunk in context.chunks]
        yield format_sse(
            "citations",
            {"items": [item.model_dump(mode="json") for item in citations]},
        )

        async with self._session_factory() as session:
            assistant_message = Message(
                id=assistant_message_id,
                conversation_id=conversation_id,
                role="assistant",
                content="".join(answer_parts),
                model=chat_model,
            )
            session.add(assistant_message)
            await session.flush()
            for position, citation in enumerate(citations):
                session.add(
                    MessageCitation(
                        message_id=assistant_message_id,
                        chunk_id=citation.chunk_id,
                        document_name=citation.document_name,
                        locator=citation.locator,
                        quoted_text=citation.quoted_text,
                        position=position,
                    )
                )
            await session.commit()

        yield format_sse("done", {})

    async def _emit_fixed_reply(
        self,
        session: AsyncSession,
        conversation_id: UUID,
        assistant_message_id: UUID,
        content: str,
        citations: list[CitationPublic],
        model: str,
        request: Request,
    ) -> AsyncIterator[str]:
        if await request.is_disconnected():
            return
        yield format_sse("token", {"text": content})
        if await request.is_disconnected():
            return
        yield format_sse(
            "citations",
            {"items": [item.model_dump(mode="json") for item in citations]},
        )
        if await request.is_disconnected():
            return
        assistant_message = Message(
            id=assistant_message_id,
            conversation_id=conversation_id,
            role="assistant",
            content=content,
            model=model,
        )
        session.add(assistant_message)
        await session.flush()
        for position, citation in enumerate(citations):
            session.add(
                MessageCitation(
                    message_id=assistant_message_id,
                    chunk_id=citation.chunk_id,
                    document_name=citation.document_name,
                    locator=citation.locator,
                    quoted_text=citation.quoted_text,
                    position=position,
                )
            )
        await session.commit()
        if not await request.is_disconnected():
            yield format_sse("done", {})

    async def _get_model_settings(
        self, session: AsyncSession, user_id: UUID
    ) -> UserModelSettings:
        model_settings = await session.scalar(
            select(UserModelSettings).where(UserModelSettings.user_id == user_id)
        )
        if model_settings is None:
            model_settings = UserModelSettings(user_id=user_id)
            session.add(model_settings)
            await session.flush()
        return model_settings

    async def _load_history(
        self, session: AsyncSession, conversation_id: UUID
    ) -> list[ChatMessage]:
        rows = (
            await session.scalars(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.created_at)
            )
        ).all()
        return [
            ChatMessage(role=row.role, content=row.content)  # type: ignore[arg-type]
            for row in rows
            if row.role in {"user", "assistant"}
        ]


async def create_conversation(
    session: AsyncSession,
    user_id: UUID,
    knowledge_base_id: UUID,
    title: str | None,
) -> Conversation:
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
    conversation = Conversation(
        user_id=user_id,
        knowledge_base_id=knowledge_base_id,
        title=(title or "新会话").strip() or "新会话",
    )
    session.add(conversation)
    await session.commit()
    return conversation
