from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rag_api.auth.router import get_current_user
from rag_api.chat.schemas import (
    CitationPublic,
    ConversationCreate,
    ConversationPublic,
    MessageCreate,
    MessagePublic,
)
from rag_api.chat.service import ChatService, create_conversation
from rag_api.core.config import Settings, get_settings
from rag_api.core.database import get_async_session_factory, get_session
from rag_api.core.models import Conversation, Message, MessageCitation, User

router = APIRouter(tags=["chat"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
CurrentUser = Annotated[User, Depends(get_current_user)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]


def get_chat_service(
    settings: SettingsDependency,
    session_factory: Annotated[
        async_sessionmaker[AsyncSession], Depends(get_async_session_factory)
    ],
) -> ChatService:
    return ChatService(session_factory, settings)


ChatServiceDependency = Annotated[ChatService, Depends(get_chat_service)]


@router.post(
    "/api/conversations",
    response_model=ConversationPublic,
    status_code=201,
)
async def create_conversation_endpoint(
    payload: ConversationCreate,
    session: SessionDependency,
    current_user: CurrentUser,
) -> Conversation:
    return await create_conversation(
        session,
        current_user.id,
        payload.knowledge_base_id,
        payload.title,
    )


@router.get("/api/conversations", response_model=list[ConversationPublic])
async def list_conversations(
    session: SessionDependency, current_user: CurrentUser
) -> list[Conversation]:
    return list(
        (
            await session.scalars(
                select(Conversation)
                .where(Conversation.user_id == current_user.id)
                .order_by(Conversation.created_at.desc())
            )
        ).all()
    )


@router.get(
    "/api/conversations/{conversation_id}/messages",
    response_model=list[MessagePublic],
)
async def list_messages(
    conversation_id: UUID,
    session: SessionDependency,
    current_user: CurrentUser,
    chat_service: ChatServiceDependency,
) -> list[MessagePublic]:
    await chat_service.get_owned_conversation(
        session, current_user.id, conversation_id
    )
    messages = (
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at)
        )
    ).all()
    output: list[MessagePublic] = []
    for message in messages:
        citations = (
            await session.scalars(
                select(MessageCitation)
                .where(MessageCitation.message_id == message.id)
                .order_by(MessageCitation.position)
            )
        ).all()
        output.append(
            MessagePublic(
                id=message.id,
                role=message.role,
                content=message.content,
                model=message.model,
                created_at=message.created_at,
                citations=[
                    CitationPublic(
                        document_name=item.document_name,
                        locator=item.locator,
                        quoted_text=item.quoted_text,
                        chunk_id=item.chunk_id,
                    )
                    for item in citations
                ],
            )
        )
    return output


@router.post("/api/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: UUID,
    payload: MessageCreate,
    request: Request,
    session: SessionDependency,
    current_user: CurrentUser,
    chat_service: ChatServiceDependency,
) -> StreamingResponse:
    await chat_service.get_owned_conversation(
        session, current_user.id, conversation_id
    )
    return StreamingResponse(
        chat_service.stream_answer(
            user=current_user,
            conversation_id=conversation_id,
            question=payload.content.strip(),
            request=request,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
