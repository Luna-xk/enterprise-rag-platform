"""Allow repeated chunk content at different document positions.

Revision ID: 0002_chunk_range_uniqueness
Revises: 0001_core_schema
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_chunk_range_uniqueness"
down_revision: str | None = "0001_core_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "uq_document_chunks_document_id_hash",
        "document_chunks",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_document_chunks_document_range",
        "document_chunks",
        ["document_id", "start_char", "end_char"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_document_chunks_document_range",
        "document_chunks",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_document_chunks_document_id_hash",
        "document_chunks",
        ["document_id", "content_hash"],
    )
