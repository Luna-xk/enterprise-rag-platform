from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    database_url: str = "postgresql+asyncpg://rag:rag@localhost:5432/rag"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "change-me"
    storage_path: str = "./data/uploads"
    max_upload_mb: int = 20
    chat_model_endpoint: str = "http://localhost:11434/v1"
    chat_model_api_key: str = "ollama"
    embedding_model_endpoint: str = "http://localhost:11434/v1"
    embedding_model_api_key: str = "ollama"
    chat_context_token_budget: int = 4096
    embedding_dimensions: int = 768
    admin_emails: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
