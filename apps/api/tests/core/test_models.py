from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio
from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from rag_api.core.models import (
    Base,
    Conversation,
    Document,
    DocumentChunk,
    IngestionJob,
    KnowledgeBase,
    Message,
    MessageCitation,
    RefreshToken,
    User,
    UserModelSettings,
)


ALL_MODELS = (
    User,
    RefreshToken,
    UserModelSettings,
    KnowledgeBase,
    Document,
    DocumentChunk,
    IngestionJob,
    Conversation,
    Message,
    MessageCitation,
)


def _unique_columns(model: type[Base]) -> set[tuple[str, ...]]:
    return {
        tuple(column.name for column in constraint.columns)
        for constraint in model.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }


def test_all_models_use_uuid_primary_keys_and_have_created_at() -> None:
    for model in ALL_MODELS:
        primary_key = model.__table__.c.id
        assert isinstance(primary_key.type, PostgreSQLUUID)
        assert "created_at" in model.__table__.c


def test_user_role_and_kb_chunk_fields_exist() -> None:
    assert "role" in User.__table__.c
    assert User.__table__.c.role.default.arg == "user"
    assert "chunk_size" in KnowledgeBase.__table__.c
    assert "overlap" in KnowledgeBase.__table__.c
    assert "is_public" in KnowledgeBase.__table__.c
    assert "parsed_text" in Document.__table__.c
    assert "similarity_threshold" in UserModelSettings.__table__.c


def test_each_user_has_only_one_model_settings_row() -> None:
    assert ("user_id",) in _unique_columns(UserModelSettings)


def test_knowledge_base_name_is_unique_per_user() -> None:
    assert ("user_id", "name") in _unique_columns(KnowledgeBase)


def test_document_hash_is_unique_per_knowledge_base() -> None:
    assert ("knowledge_base_id", "content_hash") in _unique_columns(Document)


def test_document_chunk_embedding_uses_pgvector() -> None:
    assert isinstance(DocumentChunk.__table__.c.embedding.type, Vector)


def test_document_chunk_range_is_unique_but_content_may_repeat() -> None:
    unique_columns = _unique_columns(DocumentChunk)
    assert ("document_id", "start_char", "end_char") in unique_columns
    assert ("document_id", "content_hash") not in unique_columns


def test_message_citation_keeps_display_snapshots() -> None:
    for column_name in ("document_name", "locator", "quoted_text"):
        column = MessageCitation.__table__.c[column_name]
        assert column.nullable is False


def test_document_status_and_ingestion_stage_are_constrained() -> None:
    document_checks = " ".join(
        str(constraint.sqltext)
        for constraint in Document.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    )
    job_checks = " ".join(
        str(constraint.sqltext)
        for constraint in IngestionJob.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    )

    for value in ("queued", "running", "succeeded", "failed"):
        assert value in document_checks
    for value in ("validating", "parsing", "chunking", "embedding", "indexing"):
        assert value in job_checks


def test_alembic_environment_and_core_migration_are_complete() -> None:
    api_root = Path(__file__).parents[2]
    migration_path = api_root / "alembic" / "versions" / "0001_core_schema.py"

    assert (api_root / "alembic.ini").is_file()
    assert (api_root / "alembic" / "env.py").is_file()
    migration = migration_path.read_text()
    assert migration.index("CREATE EXTENSION IF NOT EXISTS vector") < migration.index(
        "op.create_table"
    )
    assert 'postgresql_using="gin"' in migration
    assert "USING hnsw" in migration


@pytest_asyncio.fixture
async def postgres_engine() -> AsyncIterator[AsyncEngine]:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for PostgreSQL constraint tests")
    engine = create_async_engine(database_url)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_postgresql_enforces_core_uniqueness(
    postgres_engine: AsyncEngine,
) -> None:
    user_id = uuid4()
    knowledge_base_id = uuid4()
    email = f"owner-{user_id}@example.com"
    knowledge_base_name = f"Private-{knowledge_base_id}"
    content_hash = user_id.hex
    async with postgres_engine.connect() as connection:
        transaction = await connection.begin()
        try:
            await connection.execute(
                text(
                    "INSERT INTO users (id, email, password_hash) "
                    "VALUES (:id, :email, :password_hash)"
                ),
                {
                    "id": user_id,
                    "email": email,
                    "password_hash": "hash",
                },
            )
            await connection.execute(
                text("INSERT INTO user_model_settings (user_id) VALUES (:user_id)"),
                {"user_id": user_id},
            )
            await connection.execute(
                text(
                    "INSERT INTO knowledge_bases (id, user_id, name) "
                    "VALUES (:id, :user_id, :name)"
                ),
                {
                    "id": knowledge_base_id,
                    "user_id": user_id,
                    "name": knowledge_base_name,
                },
            )
            await connection.execute(
                text(
                    "INSERT INTO documents "
                    "(knowledge_base_id, original_name, storage_path, media_type, "
                    "size_bytes, content_hash) "
                    "VALUES (:knowledge_base_id, :original_name, :storage_path, "
                    ":media_type, :size_bytes, :content_hash)"
                ),
                {
                    "knowledge_base_id": knowledge_base_id,
                    "original_name": "source.pdf",
                    "storage_path": "/tmp/source.pdf",
                    "media_type": "application/pdf",
                    "size_bytes": 10,
                    "content_hash": content_hash,
                },
            )

            duplicate_statements = (
                (
                    "INSERT INTO users (email, password_hash) "
                    f"VALUES ('{email}', 'other')"
                ),
                (
                    "INSERT INTO user_model_settings (user_id) "
                    f"VALUES ('{user_id}')"
                ),
                (
                    "INSERT INTO knowledge_bases (user_id, name) "
                    f"VALUES ('{user_id}', '{knowledge_base_name}')"
                ),
                (
                    "INSERT INTO documents "
                    "(knowledge_base_id, original_name, storage_path, media_type, "
                    "size_bytes, content_hash) "
                    f"VALUES ('{knowledge_base_id}', 'copy.pdf', '/tmp/copy.pdf', "
                    f"'application/pdf', 10, '{content_hash}')"
                ),
            )
            for statement in duplicate_statements:
                with pytest.raises(IntegrityError):
                    async with connection.begin_nested():
                        await connection.execute(text(statement))
        finally:
            await transaction.rollback()
