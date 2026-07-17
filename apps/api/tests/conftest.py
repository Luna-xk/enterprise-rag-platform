from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from rag_api.core.config import get_settings
from rag_api.core.database import get_async_session_factory, get_session
from rag_api.knowledge.router import get_document_enqueuer
from rag_api.main import create_app

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    if TEST_DATABASE_URL is None:
        pytest.skip("TEST_DATABASE_URL is required for API integration tests")

    previous = {
        name: os.environ.get(name)
        for name in ("JWT_SECRET", "STORAGE_PATH", "MAX_UPLOAD_MB", "ADMIN_EMAILS")
    }
    os.environ.update(
        {
            "JWT_SECRET": "test-only-jwt-secret-at-least-32-bytes",
            "STORAGE_PATH": str(tmp_path / "uploads"),
            "MAX_UPLOAD_MB": "1",
            "ADMIN_EMAILS": "",
        }
    )
    get_settings.cache_clear()

    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def reset_database() -> None:
        async with engine.begin() as connection:
            await connection.execute(text("TRUNCATE TABLE users CASCADE"))

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    asyncio.run(reset_database())
    app = create_app()
    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_async_session_factory] = lambda: session_factory
    app.dependency_overrides[get_document_enqueuer] = lambda: (
        lambda document_id, mode="full": f"test-task-{document_id}-{mode}"
    )
    with TestClient(app) as test_client:
        yield test_client

    asyncio.run(engine.dispose())
    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    get_settings.cache_clear()


@pytest.fixture
def authorize(client: TestClient) -> Any:
    sequence = 0

    def create_user(email: str | None = None) -> dict[str, str]:
        nonlocal sequence
        sequence += 1
        address = email or f"user-{sequence}@example.com"
        response = client.post(
            "/api/auth/register",
            json={"email": address, "password": "correct horse battery staple"},
        )
        assert response.status_code == 201
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return create_user
