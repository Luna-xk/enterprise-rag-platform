from pytest import MonkeyPatch

from rag_api.core.config import Settings


def test_settings_defaults(monkeypatch: MonkeyPatch) -> None:
    for name in (
        "APP_ENV",
        "DATABASE_URL",
        "REDIS_URL",
        "JWT_SECRET",
        "STORAGE_PATH",
        "MAX_UPLOAD_MB",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = Settings(_env_file=None)

    assert settings.app_env == "development"
    assert settings.database_url == "postgresql+asyncpg://rag:rag@localhost:5432/rag"
    assert settings.redis_url == "redis://localhost:6379/0"
    assert settings.jwt_secret == "change-me"
    assert settings.storage_path == "./data/uploads"
    assert settings.max_upload_mb == 20
