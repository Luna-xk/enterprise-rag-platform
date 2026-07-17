from __future__ import annotations

import os
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

from rag_api.auth.service import resolve_role_for_email
from rag_api.core.config import get_settings
from rag_api.core.models import Document, KnowledgeBase, User, UserModelSettings


def test_new_model_fields_exist() -> None:
    assert "role" in User.__table__.c
    assert "chunk_size" in KnowledgeBase.__table__.c
    assert "overlap" in KnowledgeBase.__table__.c
    assert "category" in KnowledgeBase.__table__.c
    assert "is_public" in KnowledgeBase.__table__.c
    assert "parsed_text" in Document.__table__.c
    assert "similarity_threshold" in UserModelSettings.__table__.c


def test_resolve_role_for_email_uses_admin_emails(monkeypatch: Any) -> None:
    monkeypatch.setenv("ADMIN_EMAILS", "Admin@Example.com, other@x.com")
    get_settings.cache_clear()
    assert resolve_role_for_email("admin@example.com") == "admin"
    assert resolve_role_for_email("user@example.com") == "user"
    get_settings.cache_clear()


def test_me_includes_role(client: TestClient, authorize: Any) -> None:
    headers = authorize("member@example.com")
    response = client.get("/api/auth/me", headers=headers)
    assert response.status_code == 200
    assert response.json()["role"] == "user"


def test_admin_emails_registers_as_admin(
    client: TestClient, monkeypatch: Any
) -> None:
    monkeypatch.setenv("ADMIN_EMAILS", "boss@example.com")
    get_settings.cache_clear()
    response = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "correct horse battery staple"},
    )
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "admin"
    me = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {response.json()['access_token']}"},
    )
    assert me.json()["role"] == "admin"
    get_settings.cache_clear()


def test_non_admin_cannot_list_users(client: TestClient, authorize: Any) -> None:
    headers = authorize("normal@example.com")
    response = client.get("/api/admin/users", headers=headers)
    assert response.status_code == 403


def test_admin_can_list_users(client: TestClient, monkeypatch: Any) -> None:
    monkeypatch.setenv("ADMIN_EMAILS", "root@example.com")
    get_settings.cache_clear()
    register = client.post(
        "/api/auth/register",
        json={"email": "root@example.com", "password": "correct horse battery staple"},
    )
    assert register.status_code == 201
    headers = {"Authorization": f"Bearer {register.json()['access_token']}"}
    response = client.get("/api/admin/users", headers=headers)
    assert response.status_code == 200
    emails = {item["email"] for item in response.json()}
    assert "root@example.com" in emails
    get_settings.cache_clear()


def test_knowledge_base_chunk_and_public_fields(
    client: TestClient, monkeypatch: Any
) -> None:
    monkeypatch.setenv("ADMIN_EMAILS", "ops@example.com")
    get_settings.cache_clear()
    admin = client.post(
        "/api/auth/register",
        json={"email": "ops@example.com", "password": "correct horse battery staple"},
    )
    admin_headers = {
        "Authorization": f"Bearer {admin.json()['access_token']}"
    }
    create = client.post(
        "/api/knowledge-bases",
        headers=admin_headers,
        json={
            "name": "公开演示",
            "category": "demo",
            "chunk_size": 400,
            "overlap": 40,
            "is_public": True,
        },
    )
    assert create.status_code == 201
    body = create.json()
    assert body["chunk_size"] == 400
    assert body["overlap"] == 40
    assert body["is_public"] is True
    assert body["category"] == "demo"

    user = client.post(
        "/api/auth/register",
        json={"email": "visitor@example.com", "password": "correct horse battery staple"},
    )
    user_headers = {
        "Authorization": f"Bearer {user.json()['access_token']}"
    }
    listed = client.get(
        "/api/knowledge-bases?include_public=true",
        headers=user_headers,
    )
    assert listed.status_code == 200
    public_ids = {item["id"] for item in listed.json() if item["is_public"]}
    assert body["id"] in public_ids

    denied = client.post(
        "/api/knowledge-bases",
        headers=user_headers,
        json={"name": "尝试公开", "is_public": True},
    )
    assert denied.status_code == 403
    get_settings.cache_clear()


def test_document_pipeline_endpoints_and_isolation(
    client: TestClient, authorize: Any
) -> None:
    owner = authorize("pipeline-owner@example.com")
    other = authorize("pipeline-other@example.com")
    kb = client.post(
        "/api/knowledge-bases",
        headers=owner,
        json={"name": "流水线库", "chunk_size": 500, "overlap": 50},
    ).json()
    upload = client.post(
        f"/api/knowledge-bases/{kb['id']}/documents",
        headers=owner,
        files={"file": ("note.txt", b"hello pipeline world " * 20, "text/plain")},
    )
    assert upload.status_code == 201
    document_id = upload.json()["id"]

    detail = client.get(f"/api/documents/{document_id}/detail", headers=owner)
    assert detail.status_code == 200
    assert "parsed_text" in detail.json()
    assert detail.json()["segment_count"] == 0

    segments = client.get(
        f"/api/documents/{document_id}/segments", headers=owner
    )
    assert segments.status_code == 200
    assert segments.json() == []

    for action in ("reparse", "rechunk", "reembed"):
        response = client.post(
            f"/api/documents/{document_id}/{action}", headers=owner
        )
        assert response.status_code == 202

    assert (
        client.get(
            f"/api/documents/{document_id}/detail", headers=other
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/documents/{document_id}/reparse", headers=other
        ).status_code
        == 404
    )


def test_retrieval_debug_endpoint(
    client: TestClient, authorize: Any, monkeypatch: Any
) -> None:
    from rag_api.providers.fake import (
        FakeChatProvider,
        FakeEmbeddingProvider,
        FakeRerankProvider,
    )
    from rag_api.providers.protocols import ProviderBundle

    def fake_bundle(_settings: object, _model_settings: object) -> ProviderBundle:
        return ProviderBundle(
            chat=FakeChatProvider("ok"),
            embedding=FakeEmbeddingProvider(dimensions=768),
            rerank=FakeRerankProvider(),
        )

    monkeypatch.setattr(
        "rag_api.retrieval.router.build_provider_bundle", fake_bundle
    )
    headers = authorize("debug@example.com")
    kb = client.post(
        "/api/knowledge-bases",
        headers=headers,
        json={"name": "调试库"},
    ).json()
    response = client.post(
        "/api/retrieval/debug",
        headers=headers,
        json={
            "knowledge_base_id": kb["id"],
            "query": "anything",
            "final_top_k": 3,
            "similarity_threshold": 0.9,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["final_top_k"] == 3
    assert payload["similarity_threshold"] == 0.9
    assert payload["hits"] == []

    missing = client.post(
        "/api/retrieval/debug",
        headers=headers,
        json={
            "knowledge_base_id": str(uuid4()),
            "query": "missing",
        },
    )
    assert missing.status_code == 200
    assert missing.json()["hits"] == []

def test_public_kb_conversation_allowed(
    client: TestClient, monkeypatch: Any
) -> None:
    monkeypatch.setenv("ADMIN_EMAILS", "pub-admin@example.com")
    get_settings.cache_clear()
    admin = client.post(
        "/api/auth/register",
        json={
            "email": "pub-admin@example.com",
            "password": "correct horse battery staple",
        },
    )
    admin_headers = {
        "Authorization": f"Bearer {admin.json()['access_token']}"
    }
    kb = client.post(
        "/api/knowledge-bases",
        headers=admin_headers,
        json={"name": "客服公开库", "is_public": True},
    ).json()
    user = client.post(
        "/api/auth/register",
        json={
            "email": "pub-user@example.com",
            "password": "correct horse battery staple",
        },
    )
    user_headers = {
        "Authorization": f"Bearer {user.json()['access_token']}"
    }
    conversation = client.post(
        "/api/conversations",
        headers=user_headers,
        json={"knowledge_base_id": kb["id"], "title": "客服"},
    )
    assert conversation.status_code == 201
    assert conversation.json()["knowledge_base_id"] == kb["id"]
    get_settings.cache_clear()


def test_change_password_and_login_with_new_password(
    client: TestClient, authorize: Any
) -> None:
    headers = authorize("pwd@example.com")
    wrong = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={
            "current_password": "not-the-password",
            "new_password": "brand new password 123",
        },
    )
    assert wrong.status_code == 400

    ok = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={
            "current_password": "correct horse battery staple",
            "new_password": "brand new password 123",
        },
    )
    assert ok.status_code == 204

    login = client.post(
        "/api/auth/login",
        json={
            "email": "pwd@example.com",
            "password": "brand new password 123",
        },
    )
    assert login.status_code == 200


def test_admin_can_toggle_user_and_role(
    client: TestClient, monkeypatch: Any
) -> None:
    monkeypatch.setenv("ADMIN_EMAILS", "keeper@example.com")
    get_settings.cache_clear()
    admin = client.post(
        "/api/auth/register",
        json={
            "email": "keeper@example.com",
            "password": "correct horse battery staple",
        },
    )
    admin_headers = {
        "Authorization": f"Bearer {admin.json()['access_token']}"
    }
    member = client.post(
        "/api/auth/register",
        json={
            "email": "member-toggle@example.com",
            "password": "correct horse battery staple",
        },
    )
    member_id = member.json()["user"]["id"]

    promote = client.patch(
        f"/api/admin/users/{member_id}",
        headers=admin_headers,
        json={"role": "admin"},
    )
    assert promote.status_code == 200
    assert promote.json()["role"] == "admin"

    deactivate = client.patch(
        f"/api/admin/users/{member_id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert deactivate.status_code == 200
    assert deactivate.json()["is_active"] is False

    blocked = client.post(
        "/api/auth/login",
        json={
            "email": "member-toggle@example.com",
            "password": "correct horse battery staple",
        },
    )
    assert blocked.status_code == 401

    self_demote = client.patch(
        f"/api/admin/users/{admin.json()['user']['id']}",
        headers=admin_headers,
        json={"role": "user"},
    )
    assert self_demote.status_code == 400
    get_settings.cache_clear()


def test_alembic_admin_migration_present() -> None:
    from pathlib import Path

    migration = (
        Path(__file__).parents[2]
        / "alembic"
        / "versions"
        / "0005_admin_product_upgrade.py"
    )
    text = migration.read_text()
    assert "role" in text
    assert "parsed_text" in text
    assert "similarity_threshold" in text
    assert "is_public" in text
    assert os.path.isfile(migration)
