import json
import logging
from io import StringIO
from uuid import UUID

from fastapi.testclient import TestClient
from rag_api.core.logging import configure_logging
from rag_api.main import create_app


def test_health() -> None:
    response = TestClient(create_app()).get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_request_id_is_preserved() -> None:
    response = TestClient(create_app()).get(
        "/api/health", headers={"X-Request-ID": "request-from-client"}
    )

    assert response.headers["X-Request-ID"] == "request-from-client"


def test_request_id_is_generated_when_missing() -> None:
    response = TestClient(create_app()).get("/api/health")

    assert str(UUID(response.headers["X-Request-ID"])) == response.headers["X-Request-ID"]


def test_access_log_is_structured_and_contains_request_context() -> None:
    stream = StringIO()
    configure_logging(stream=stream, force=True)

    response = TestClient(create_app()).get(
        "/api/health", headers={"X-Request-ID": "logged-request"}
    )
    payload = json.loads(stream.getvalue().strip())

    assert payload["request_id"] == "logged-request"
    assert payload["method"] == "GET"
    assert payload["path"] == "/api/health"
    assert payload["status_code"] == response.status_code
    assert isinstance(payload["duration_ms"], float)
    assert payload["duration_ms"] >= 0


def test_exception_response_has_request_id_and_access_log() -> None:
    stream = StringIO()
    configure_logging(stream=stream, force=True)
    app = create_app()

    @app.get("/api/error")
    async def error() -> None:
        raise RuntimeError("expected test failure")

    response = TestClient(app, raise_server_exceptions=False).get(
        "/api/error", headers={"X-Request-ID": "failed-request"}
    )
    payload = json.loads(stream.getvalue().strip())

    assert response.status_code == 500
    assert response.headers["X-Request-ID"] == "failed-request"
    assert payload["request_id"] == "failed-request"
    assert payload["status_code"] == 500
    assert isinstance(payload["duration_ms"], float)
    assert payload["duration_ms"] >= 0


def test_logging_filter_redacts_sensitive_fields() -> None:
    stream = StringIO()
    configure_logging(stream=stream, force=True)

    logging.getLogger("rag_api.access").info(
        "credentials",
        extra={
            "Authorization": "Bearer secret",
            "Cookie": "session=secret",
            "password": "secret",
            "Token": "secret",
            "api_key": "secret",
        },
    )
    payload = json.loads(stream.getvalue().strip())

    for field in ("Authorization", "Cookie", "password", "Token", "api_key"):
        assert payload[field] == "[REDACTED]"


def test_logging_filter_redacts_nested_dicts_and_lists() -> None:
    stream = StringIO()
    configure_logging(stream=stream, force=True)

    logging.getLogger("rag_api.access").info(
        "nested credentials",
        extra={
            "context": {
                "Authorization": "Bearer nested-auth-secret",
                "items": [
                    {"COOKIE": "nested-cookie-secret"},
                    {"pass-word": "nested-password-secret"},
                    {"api-key": "nested-api-key-secret"},
                    {"ToKeN": "nested-token-secret"},
                    {"token_value": "nested-token-value-secret"},
                ],
            }
        },
    )
    output = stream.getvalue().strip()
    payload = json.loads(output)

    assert "nested-auth-secret" not in output
    assert "nested-cookie-secret" not in output
    assert "nested-password-secret" not in output
    assert "nested-api-key-secret" not in output
    assert "nested-token-secret" not in output
    assert "nested-token-value-secret" not in output
    assert payload["context"]["Authorization"] == "[REDACTED]"
    for item in payload["context"]["items"]:
        assert next(iter(item.values())) == "[REDACTED]"


def test_logging_filter_redacts_sensitive_values_in_message_text() -> None:
    stream = StringIO()
    configure_logging(stream=stream, force=True)

    logging.getLogger("rag_api.access").info(
        "Authorization: Bearer message-auth-secret; "
        "COOKIE=message-cookie-secret; "
        "Pass-Word : message-password-secret; "
        "token_value=message-token-secret; "
        "API Key: message-api-key-secret"
    )
    output = stream.getvalue().strip()

    for secret in (
        "message-auth-secret",
        "message-cookie-secret",
        "message-password-secret",
        "message-token-secret",
        "message-api-key-secret",
    ):
        assert secret not in output
