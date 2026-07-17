from typing import Any

from fastapi.testclient import TestClient

PUBLIC_FIELDS = {
    "chat_model",
    "embedding_model",
    "rerank_model",
    "temperature",
    "vector_top_k",
    "fts_top_k",
    "final_top_k",
    "rerank_enabled",
    "similarity_threshold",
}


def test_model_settings_are_private_and_persist_allowed_fields(
    client: TestClient, authorize: Any
) -> None:
    first_user = authorize("first@example.com")
    defaults = client.get("/api/model-settings", headers=first_user)
    assert defaults.status_code == 200
    assert set(defaults.json()) == PUBLIC_FIELDS

    payload = {
        "chat_model": "qwen3:8b",
        "embedding_model": "nomic-embed-text",
        "rerank_model": "bge-reranker",
        "temperature": 0.1,
        "vector_top_k": 24,
        "fts_top_k": 18,
        "final_top_k": 6,
        "rerank_enabled": True,
        "similarity_threshold": 0.25,
    }
    update = client.put(
        "/api/model-settings", headers=first_user, json=payload
    )
    assert update.status_code == 200
    assert update.json() == payload
    assert client.get(
        "/api/model-settings", headers=first_user
    ).json() == payload

    second_user = authorize("second@example.com")
    second_settings = client.get(
        "/api/model-settings", headers=second_user
    ).json()
    assert second_settings != payload
    assert second_settings["chat_model"] == "qwen2.5:3b"


def test_model_settings_reject_secrets_and_endpoints(
    client: TestClient, authorize: Any
) -> None:
    headers = authorize()

    for forbidden_field in (
        "api_key",
        "chat_model_api_key",
        "chat_model_endpoint",
        "provider",
    ):
        response = client.put(
            "/api/model-settings",
            headers=headers,
            json={forbidden_field: "must-not-be-accepted"},
        )
        assert response.status_code == 422
        assert forbidden_field not in client.get(
            "/api/model-settings", headers=headers
        ).json()
