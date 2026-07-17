from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from rag_api.chat.router import get_chat_service
from rag_api.chat.service import ChatService
from rag_api.core.config import get_settings
from rag_api.core.database import get_async_session_factory
from rag_api.core.models import (
    Conversation,
    Document,
    DocumentChunk,
    KnowledgeBase,
    Message,
    User,
)
from rag_api.providers.fake import (
    FakeChatProvider,
    FakeEmbeddingProvider,
    FakeRerankProvider,
)
from rag_api.providers.protocols import ProviderBundle


def parse_sse(raw: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in raw.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = "message"
        data_line = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.removeprefix("event:").strip()
            elif line.startswith("data:"):
                data_line = line.removeprefix("data:").strip()
        events.append((event_name, json.loads(data_line)))
    return events


@pytest.fixture
def chat_client(client: TestClient) -> Iterator[TestClient]:
    def fake_provider_factory(_settings: object, _model_settings: object) -> ProviderBundle:
        return ProviderBundle(
            chat=FakeChatProvider("基于资料，项目代号是 Phoenix。"),
            embedding=FakeEmbeddingProvider(dimensions=768),
            rerank=FakeRerankProvider(),
        )

    session_factory = client.app.dependency_overrides[get_async_session_factory]()
    app = client.app
    app.dependency_overrides[get_chat_service] = lambda: ChatService(
        session_factory,
        get_settings(),
        provider_factory=fake_provider_factory,
    )
    yield client
    app.dependency_overrides.pop(get_chat_service, None)


@pytest.fixture
def seeded_chat_kb(chat_client: TestClient, authorize: Any) -> dict[str, Any]:
    headers = authorize("chat-owner@example.com")
    kb_response = chat_client.post(
        "/api/knowledge-bases",
        headers=headers,
        json={"name": "聊天资料库", "description": "测试"},
    )
    assert kb_response.status_code == 201
    knowledge_base_id = kb_response.json()["id"]

    database_url = __import__("os").environ["TEST_DATABASE_URL"]
    engine = create_async_engine(database_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    embedder = FakeEmbeddingProvider(dimensions=768)
    content = "项目代号 Phoenix，用于内部 RAG 平台验证。"

    async def seed() -> None:
        async with factory() as session:
            kb = await session.get(KnowledgeBase, UUID(knowledge_base_id))
            assert kb is not None
            document = Document(
                knowledge_base_id=kb.id,
                original_name="guide.md",
                storage_path="/tmp/guide.md",
                media_type="text/markdown",
                size_bytes=len(content),
                content_hash="chat-seed-doc",
                status="succeeded",
            )
            session.add(document)
            await session.flush()
            embedding = (await embedder.embed([content]))[0]
            session.add(
                DocumentChunk(
                    document_id=document.id,
                    content=content,
                    page_number=2,
                    section_title="项目说明",
                    start_char=0,
                    end_char=len(content),
                    content_hash="chat-seed-chunk",
                    search_vector=func.to_tsvector("simple", content),
                    embedding=embedding,
                )
            )
            await session.commit()

    import asyncio

    asyncio.run(seed())
    asyncio.run(engine.dispose())

    conversation_response = chat_client.post(
        "/api/conversations",
        headers=headers,
        json={"knowledge_base_id": knowledge_base_id, "title": "测试会话"},
    )
    assert conversation_response.status_code == 201
    return {
        "headers": headers,
        "knowledge_base_id": knowledge_base_id,
        "conversation_id": conversation_response.json()["id"],
    }


def test_chat_sse_streams_answer_citations_and_persists_messages(
    chat_client: TestClient, seeded_chat_kb: dict[str, Any]
) -> None:
    response = chat_client.post(
        f"/api/conversations/{seeded_chat_kb['conversation_id']}/messages",
        headers=seeded_chat_kb["headers"],
        json={"content": "项目代号是什么？"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    events = parse_sse(response.text)
    event_names = [name for name, _ in events]
    assert event_names[:1] == ["meta"]
    assert "token" in event_names
    assert "citations" in event_names
    assert event_names[-1] == "done"

    tokens = "".join(payload["text"] for name, payload in events if name == "token")
    assert "Phoenix" in tokens

    citation_items = next(payload["items"] for name, payload in events if name == "citations")
    assert citation_items[0]["document_name"] == "guide.md"
    assert citation_items[0]["locator"] == "第 2 页"
    assert "Phoenix" in citation_items[0]["quoted_text"]

    history = chat_client.get(
        f"/api/conversations/{seeded_chat_kb['conversation_id']}/messages",
        headers=seeded_chat_kb["headers"],
    )
    assert history.status_code == 200
    messages = history.json()
    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant"
    assert messages[1]["citations"]


def test_chat_without_retrieval_returns_explicit_reply(
    chat_client: TestClient, authorize: Any
) -> None:
    headers = authorize("empty-kb@example.com")
    kb_response = chat_client.post(
        "/api/knowledge-bases",
        headers=headers,
        json={"name": "空库", "description": None},
    )
    conversation_response = chat_client.post(
        "/api/conversations",
        headers=headers,
        json={"knowledge_base_id": kb_response.json()["id"]},
    )
    response = chat_client.post(
        f"/api/conversations/{conversation_response.json()['id']}/messages",
        headers=headers,
        json={"content": "项目代号是什么？"},
    )
    tokens = "".join(
        payload["text"]
        for name, payload in parse_sse(response.text)
        if name == "token"
    )
    assert "没有找到" in tokens


def test_cross_user_conversation_access_returns_404(
    chat_client: TestClient, seeded_chat_kb: dict[str, Any], authorize: Any
) -> None:
    other_headers = authorize("chat-other@example.com")
    response = chat_client.post(
        f"/api/conversations/{seeded_chat_kb['conversation_id']}/messages",
        headers=other_headers,
        json={"content": "越权提问"},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_disconnect_does_not_persist_assistant_message() -> None:
    import os

    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required")

    engine = create_async_engine(database_url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE TABLE users CASCADE"))

    async with factory() as session:
        user = User(email="disconnect@example.com", password_hash="hash")
        session.add(user)
        await session.flush()
        kb = KnowledgeBase(user_id=user.id, name="KB")
        session.add(kb)
        await session.flush()
        content = "断开测试资料 Phoenix"
        document = Document(
            knowledge_base_id=kb.id,
            original_name="guide.md",
            storage_path="/tmp/guide.md",
            media_type="text/markdown",
            size_bytes=len(content),
            content_hash="disconnect-doc",
            status="succeeded",
        )
        session.add(document)
        await session.flush()
        embedder = FakeEmbeddingProvider(dimensions=768)
        embedding = (await embedder.embed([content]))[0]
        session.add(
            DocumentChunk(
                document_id=document.id,
                content=content,
                page_number=1,
                section_title="说明",
                start_char=0,
                end_char=len(content),
                content_hash="disconnect-chunk",
                search_vector=func.to_tsvector("simple", content),
                embedding=embedding,
            )
        )
        conversation = Conversation(
            user_id=user.id, knowledge_base_id=kb.id, title="会话"
        )
        session.add(conversation)
        await session.commit()
        user_id = user.id
        conversation_id = conversation.id

    disconnect_calls = 0

    async def is_disconnected() -> bool:
        nonlocal disconnect_calls
        disconnect_calls += 1
        return disconnect_calls > 1

    request = AsyncMock()
    request.is_disconnected = is_disconnected

    class ManyTokenChatProvider:
        async def stream(self, messages: object) -> Any:
            del messages
            for token in ("第", "一", "段", "很", "长"):
                yield token

    def provider_factory(_settings: object, _model_settings: object) -> ProviderBundle:
        return ProviderBundle(
            chat=ManyTokenChatProvider(),
            embedding=FakeEmbeddingProvider(dimensions=768),
            rerank=FakeRerankProvider(),
        )

    service = ChatService(
        factory,
        get_settings(),
        provider_factory=provider_factory,
    )
    user = User(id=user_id, email="disconnect@example.com", password_hash="hash")

    events = [
        event
        async for event in service.stream_answer(
            user=user,
            conversation_id=conversation_id,
            question="测试断开",
            request=request,
        )
    ]
    assert events
    assert not any(event.startswith("event: done") for event in events)

    async with factory() as session:
        messages = (
            await session.scalars(
                select(Message).where(Message.conversation_id == conversation_id)
            )
        ).all()
        assert len(messages) == 1
        assert messages[0].role == "user"

    await engine.dispose()
