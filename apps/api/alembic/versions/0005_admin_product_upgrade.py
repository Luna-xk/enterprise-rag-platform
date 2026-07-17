"""Admin roles, KB chunk config, parsed text, public KB, similarity threshold.

Revision ID: 0005_admin_product_upgrade
Revises: 0004_ollama_default_models
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_admin_product_upgrade"
down_revision: str | None = "0004_ollama_default_models"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "role",
            sa.String(length=16),
            server_default="user",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('admin', 'user')",
    )

    op.add_column(
        "knowledge_bases",
        sa.Column(
            "chunk_size",
            sa.Integer(),
            server_default="800",
            nullable=False,
        ),
    )
    op.add_column(
        "knowledge_bases",
        sa.Column(
            "overlap",
            sa.Integer(),
            server_default="120",
            nullable=False,
        ),
    )
    op.add_column(
        "knowledge_bases",
        sa.Column("category", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "knowledge_bases",
        sa.Column(
            "is_public",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
    )

    op.add_column(
        "documents",
        sa.Column("parsed_text", sa.Text(), nullable=True),
    )

    op.add_column(
        "user_model_settings",
        sa.Column(
            "similarity_threshold",
            sa.Float(),
            server_default="0.2",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("user_model_settings", "similarity_threshold")
    op.drop_column("documents", "parsed_text")
    op.drop_column("knowledge_bases", "is_public")
    op.drop_column("knowledge_bases", "category")
    op.drop_column("knowledge_bases", "overlap")
    op.drop_column("knowledge_bases", "chunk_size")
    op.drop_constraint("ck_users_role", "users", type_="check")
    op.drop_column("users", "role")
