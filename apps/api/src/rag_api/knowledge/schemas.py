from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    category: str | None = Field(default=None, max_length=255)
    chunk_size: int = Field(default=800, ge=100, le=4000)
    overlap: int = Field(default=120, ge=0, le=2000)
    is_public: bool = False


class KnowledgeBaseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    category: str | None = Field(default=None, max_length=255)
    chunk_size: int | None = Field(default=None, ge=100, le=4000)
    overlap: int | None = Field(default=None, ge=0, le=2000)
    is_public: bool | None = None


class KnowledgeBasePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    category: str | None
    chunk_size: int
    overlap: int
    is_public: bool
    created_at: datetime
    updated_at: datetime


class DocumentPublic(BaseModel):
    id: UUID
    knowledge_base_id: UUID
    original_name: str
    media_type: str
    size_bytes: int
    content_hash: str
    status: str
    error_message: str | None
    job_id: UUID
    created_at: datetime


class DocumentDetail(DocumentPublic):
    parsed_text: str | None
    segment_count: int
    stage: str
    progress: int


class SegmentPublic(BaseModel):
    id: UUID
    document_id: UUID
    content: str
    page_number: int | None
    section_title: str | None
    start_char: int
    end_char: int
    has_embedding: bool


class JobPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    stage: str
    progress: int
    attempt_count: int
    error_message: str | None
