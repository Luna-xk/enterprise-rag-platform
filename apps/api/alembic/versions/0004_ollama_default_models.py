"""Default model names to Ollama-friendly values.

Revision ID: 0004_ollama_default_models
Revises: 0003_embedding_768_dimensions
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_ollama_default_models"
down_revision: str | None = "0003_embedding_768_dimensions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "user_model_settings",
        "chat_model",
        existing_type=sa.String(length=255),
        server_default="qwen2.5:3b",
        existing_nullable=False,
    )
    op.alter_column(
        "user_model_settings",
        "embedding_model",
        existing_type=sa.String(length=255),
        server_default="nomic-embed-text",
        existing_nullable=False,
    )
    op.execute(
        "UPDATE user_model_settings "
        "SET chat_model = 'qwen2.5:3b' "
        "WHERE chat_model IN ('gpt-4o-mini')"
    )
    op.execute(
        "UPDATE user_model_settings "
        "SET embedding_model = 'nomic-embed-text' "
        "WHERE embedding_model IN ('text-embedding-3-small')"
    )


def downgrade() -> None:
    op.alter_column(
        "user_model_settings",
        "chat_model",
        existing_type=sa.String(length=255),
        server_default="gpt-4o-mini",
        existing_nullable=False,
    )
    op.alter_column(
        "user_model_settings",
        "embedding_model",
        existing_type=sa.String(length=255),
        server_default="text-embedding-3-small",
        existing_nullable=False,
    )
