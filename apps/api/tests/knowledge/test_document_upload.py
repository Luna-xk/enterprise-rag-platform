from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from rag_api.core.config import get_settings


def create_knowledge_base(
    client: TestClient, headers: dict[str, str], name: str = "资料库"
) -> str:
    response = client.post(
        "/api/knowledge-bases",
        headers=headers,
        json={"name": name, "description": None},
    )
    assert response.status_code == 201
    return response.json()["id"]


@pytest.mark.parametrize(
    ("filename", "media_type", "content"),
    [
        ("guide.pdf", "application/pdf", b"%PDF-1.4 test"),
        (
            "guide.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            b"PK docx test",
        ),
        ("guide.md", "text/markdown", b"# Markdown"),
        ("guide.txt", "text/plain", b"plain text"),
    ],
)
def test_upload_accepts_supported_files_and_creates_queued_job(
    client: TestClient,
    authorize: Any,
    filename: str,
    media_type: str,
    content: bytes,
) -> None:
    headers = authorize()
    knowledge_base_id = create_knowledge_base(client, headers)

    response = client.post(
        f"/api/knowledge-bases/{knowledge_base_id}/documents",
        headers=headers,
        files={"file": (filename, content, media_type)},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["original_name"] == filename
    assert payload["status"] == "queued"
    job = client.get(f"/api/jobs/{payload['job_id']}", headers=headers)
    assert job.status_code == 200
    assert job.json()["stage"] == "validating"
    assert job.json()["progress"] == 0

    stored_files = list(Path(get_settings().storage_path).rglob(f"source{Path(filename).suffix}"))
    assert len(stored_files) == 1
    assert filename not in str(stored_files[0])


@pytest.mark.parametrize(
    ("filename", "media_type"),
    [
        ("guide.exe", "application/octet-stream"),
        ("guide.pdf", "text/plain"),
        ("guide.txt", "application/pdf"),
    ],
)
def test_upload_rejects_invalid_extension_or_mime(
    client: TestClient,
    authorize: Any,
    filename: str,
    media_type: str,
) -> None:
    headers = authorize()
    knowledge_base_id = create_knowledge_base(client, headers)

    response = client.post(
        f"/api/knowledge-bases/{knowledge_base_id}/documents",
        headers=headers,
        files={"file": (filename, b"invalid", media_type)},
    )

    assert response.status_code == 422


def test_upload_rejects_oversized_and_duplicate_files(
    client: TestClient, authorize: Any
) -> None:
    headers = authorize()
    knowledge_base_id = create_knowledge_base(client, headers)
    endpoint = f"/api/knowledge-bases/{knowledge_base_id}/documents"

    too_large = client.post(
        endpoint,
        headers=headers,
        files={"file": ("large.txt", b"x" * (1024 * 1024 + 1), "text/plain")},
    )
    assert too_large.status_code == 422

    first = client.post(
        endpoint,
        headers=headers,
        files={"file": ("one.txt", b"same content", "text/plain")},
    )
    duplicate = client.post(
        endpoint,
        headers=headers,
        files={"file": ("two.txt", b"same content", "text/plain")},
    )
    assert first.status_code == 201
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "Document already exists"


def test_document_and_job_are_isolated_and_only_failed_job_can_retry(
    client: TestClient, authorize: Any
) -> None:
    owner_headers = authorize("owner@example.com")
    knowledge_base_id = create_knowledge_base(client, owner_headers)
    upload = client.post(
        f"/api/knowledge-bases/{knowledge_base_id}/documents",
        headers=owner_headers,
        files={"file": ("guide.txt", b"guide", "text/plain")},
    ).json()
    other_headers = authorize("other@example.com")

    assert client.get(
        f"/api/documents/{upload['id']}", headers=other_headers
    ).status_code == 404
    assert client.get(
        f"/api/jobs/{upload['job_id']}", headers=other_headers
    ).status_code == 404
    assert client.post(
        f"/api/jobs/{upload['job_id']}/retry", headers=owner_headers
    ).status_code == 409

    async def mark_failed() -> None:
        assert os.getenv("TEST_DATABASE_URL")
        engine = create_async_engine(os.environ["TEST_DATABASE_URL"], poolclass=NullPool)
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "UPDATE documents SET status='failed' WHERE id=:document_id"
                ),
                {"document_id": UUID(upload["id"])},
            )
            await connection.execute(
                text(
                    "UPDATE ingestion_jobs SET error_message='failed' WHERE id=:job_id"
                ),
                {"job_id": UUID(upload["job_id"])},
            )
        await engine.dispose()

    asyncio.run(mark_failed())
    retry = client.post(
        f"/api/jobs/{upload['job_id']}/retry", headers=owner_headers
    )
    assert retry.status_code == 202
    assert retry.json()["stage"] == "validating"
    assert retry.json()["progress"] == 0
    assert retry.json()["error_message"] is None


def test_delete_document_removes_file_and_chunks_but_keeps_citation_snapshot(
    client: TestClient, authorize: Any
) -> None:
    headers = authorize()
    user_id = UUID(client.get("/api/auth/me", headers=headers).json()["id"])
    knowledge_base_id = UUID(create_knowledge_base(client, headers))
    upload = client.post(
        f"/api/knowledge-bases/{knowledge_base_id}/documents",
        headers=headers,
        files={"file": ("guide.txt", b"quoted source", "text/plain")},
    ).json()
    document_id = UUID(upload["id"])
    chunk_id, conversation_id, message_id, citation_id = (
        uuid4(),
        uuid4(),
        uuid4(),
        uuid4(),
    )

    async def create_history() -> None:
        assert os.getenv("TEST_DATABASE_URL")
        engine = create_async_engine(os.environ["TEST_DATABASE_URL"], poolclass=NullPool)
        embedding = "[" + ",".join(["0"] * 768) + "]"
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO document_chunks "
                    "(id, document_id, content, start_char, end_char, content_hash, "
                    "search_vector, embedding) "
                    "VALUES (:id, :document_id, 'quoted source', 0, 13, 'chunk-hash', "
                    "to_tsvector('simple', 'quoted source'), CAST(:embedding AS vector))"
                ),
                {
                    "id": chunk_id,
                    "document_id": document_id,
                    "embedding": embedding,
                },
            )
            await connection.execute(
                text(
                    "INSERT INTO conversations (id, user_id, knowledge_base_id, title) "
                    "VALUES (:id, :user_id, :knowledge_base_id, 'History')"
                ),
                {
                    "id": conversation_id,
                    "user_id": user_id,
                    "knowledge_base_id": knowledge_base_id,
                },
            )
            await connection.execute(
                text(
                    "INSERT INTO messages (id, conversation_id, role, content) "
                    "VALUES (:id, :conversation_id, 'assistant', 'answer')"
                ),
                {"id": message_id, "conversation_id": conversation_id},
            )
            await connection.execute(
                text(
                    "INSERT INTO message_citations "
                    "(id, message_id, chunk_id, document_name, locator, quoted_text, position) "
                    "VALUES (:id, :message_id, :chunk_id, 'guide.txt', '第 1 段', "
                    "'quoted source', 0)"
                ),
                {
                    "id": citation_id,
                    "message_id": message_id,
                    "chunk_id": chunk_id,
                },
            )
        await engine.dispose()

    asyncio.run(create_history())
    stored_file = next(Path(get_settings().storage_path).rglob("source.txt"))
    assert stored_file.exists()

    response = client.delete(f"/api/documents/{document_id}", headers=headers)
    assert response.status_code == 204
    assert not stored_file.exists()

    async def citation_snapshot() -> tuple[int, UUID | None, str]:
        engine = create_async_engine(os.environ["TEST_DATABASE_URL"], poolclass=NullPool)
        async with engine.connect() as connection:
            chunk_count = await connection.scalar(
                text("SELECT count(*) FROM document_chunks WHERE id=:id"),
                {"id": chunk_id},
            )
            citation = (
                await connection.execute(
                    text(
                        "SELECT chunk_id, quoted_text FROM message_citations WHERE id=:id"
                    ),
                    {"id": citation_id},
                )
            ).one()
        await engine.dispose()
        return int(chunk_count or 0), citation.chunk_id, citation.quoted_text

    assert asyncio.run(citation_snapshot()) == (0, None, "quoted source")
