from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from rag_api.core.config import get_settings
from rag_api.core.database import get_session
from rag_api.main import create_app

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    TEST_DATABASE_URL is None,
    reason="TEST_DATABASE_URL is required for authentication integration tests",
)


@pytest.fixture
def client() -> Iterator[TestClient]:
    assert TEST_DATABASE_URL is not None
    previous_jwt_secret = os.environ.get("JWT_SECRET")
    os.environ["JWT_SECRET"] = "test-only-jwt-secret-at-least-32-bytes"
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
    with TestClient(app) as test_client:
        yield test_client
    asyncio.run(engine.dispose())
    if previous_jwt_secret is None:
        os.environ.pop("JWT_SECRET", None)
    else:
        os.environ["JWT_SECRET"] = previous_jwt_secret
    get_settings.cache_clear()


def register(client: TestClient, email: str = "Owner@Example.com") -> dict[str, object]:
    response = client.post(
        "/api/auth/register",
        json={"email": f"  {email}  ", "password": "correct horse battery staple"},
    )
    assert response.status_code == 201
    return response.json()


def test_register_normalizes_email_and_sets_http_only_refresh_cookie(
    client: TestClient,
) -> None:
    payload = register(client)

    assert payload["access_token"]
    assert payload["token_type"] == "bearer"
    assert payload["user"]["email"] == "owner@example.com"
    assert "password" not in payload["user"]
    assert "refresh_token" not in payload
    cookie = client.cookies.get("refresh_token")
    assert cookie is not None
    set_cookie = client.post(
        "/api/auth/login",
        json={
            "email": "owner@example.com",
            "password": "correct horse battery staple",
        },
    ).headers["set-cookie"]
    assert "HttpOnly" in set_cookie
    assert "Path=/api/auth" in set_cookie
    assert "SameSite=lax" in set_cookie


def test_register_rejects_duplicate_normalized_email(client: TestClient) -> None:
    register(client)

    response = client.post(
        "/api/auth/register",
        json={
            "email": "owner@example.com",
            "password": "another correct horse battery staple",
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Email already registered"


def test_login_rejects_wrong_password(client: TestClient) -> None:
    register(client)

    response = client.post(
        "/api/auth/login",
        json={"email": "owner@example.com", "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"


def test_refresh_rotates_token_and_rejects_the_previous_token(
    client: TestClient,
) -> None:
    register(client)
    previous_token = client.cookies["refresh_token"]

    response = client.post("/api/auth/refresh")

    assert response.status_code == 200
    rotated_token = client.cookies["refresh_token"]
    assert rotated_token != previous_token
    client.cookies.set("refresh_token", previous_token, path="/api/auth")
    stale_response = client.post("/api/auth/refresh")
    assert stale_response.status_code == 401


def test_logout_revokes_refresh_token(client: TestClient) -> None:
    register(client)

    logout_response = client.post("/api/auth/logout")
    refresh_response = client.post("/api/auth/refresh")

    assert logout_response.status_code == 204
    assert refresh_response.status_code == 401


def test_me_returns_current_user(client: TestClient) -> None:
    payload = register(client)

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {payload['access_token']}"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "owner@example.com"
    assert response.json()["role"] == "user"
    assert payload["user"]["role"] == "user"
