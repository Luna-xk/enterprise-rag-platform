from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None


class KnowledgeBaseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None


class KnowledgeBasePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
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


class JobPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    stage: str
    progress: int
    attempt_count: int
    error_message: str | None
