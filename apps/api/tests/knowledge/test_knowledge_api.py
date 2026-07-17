from typing import Any

from fastapi.testclient import TestClient


def test_knowledge_base_crud_and_user_isolation(
    client: TestClient, authorize: Any
) -> None:
    owner_headers = authorize("owner@example.com")
    create_response = client.post(
        "/api/knowledge-bases",
        headers=owner_headers,
        json={"name": "产品资料", "description": "内部产品文档"},
    )
    assert create_response.status_code == 201
    knowledge_base = create_response.json()
    knowledge_base_id = knowledge_base["id"]
    assert knowledge_base["name"] == "产品资料"

    list_response = client.get("/api/knowledge-bases", headers=owner_headers)
    assert list_response.status_code == 200
    assert [item["id"] for item in list_response.json()] == [knowledge_base_id]

    other_headers = authorize("other@example.com")
    assert client.get(
        f"/api/knowledge-bases/{knowledge_base_id}", headers=other_headers
    ).status_code == 404
    assert client.patch(
        f"/api/knowledge-bases/{knowledge_base_id}",
        headers=other_headers,
        json={"name": "越权修改"},
    ).status_code == 404
    assert client.delete(
        f"/api/knowledge-bases/{knowledge_base_id}", headers=other_headers
    ).status_code == 404
    assert client.get(
        "/api/knowledge-bases", headers=other_headers
    ).json() == []

    update_response = client.patch(
        f"/api/knowledge-bases/{knowledge_base_id}",
        headers=owner_headers,
        json={"name": "产品手册", "description": None},
    )
    assert update_response.status_code == 200
    assert update_response.json()["name"] == "产品手册"
    assert update_response.json()["description"] is None

    delete_response = client.delete(
        f"/api/knowledge-bases/{knowledge_base_id}", headers=owner_headers
    )
    assert delete_response.status_code == 204
    assert client.get(
        f"/api/knowledge-bases/{knowledge_base_id}", headers=owner_headers
    ).status_code == 404


def test_knowledge_base_name_must_be_unique_per_user(
    client: TestClient, authorize: Any
) -> None:
    headers = authorize()
    payload = {"name": "研发资料", "description": None}

    assert client.post(
        "/api/knowledge-bases", headers=headers, json=payload
    ).status_code == 201
    duplicate = client.post(
        "/api/knowledge-bases", headers=headers, json=payload
    )

    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "Knowledge base name already exists"
