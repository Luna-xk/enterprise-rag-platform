from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rag_api.auth.router import get_current_user
from rag_api.core.database import get_session
from rag_api.core.models import User, UserModelSettings

router = APIRouter(prefix="/api/model-settings", tags=["model-settings"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
CurrentUser = Annotated[User, Depends(get_current_user)]


class ModelSettingsPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chat_model: str
    embedding_model: str
    rerank_model: str | None
    temperature: float
    vector_top_k: int
    fts_top_k: int
    final_top_k: int
    rerank_enabled: bool
    similarity_threshold: float


class ModelSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chat_model: str | None = Field(default=None, min_length=1, max_length=255)
    embedding_model: str | None = Field(
        default=None, min_length=1, max_length=255
    )
    rerank_model: str | None = Field(default=None, max_length=255)
    temperature: float | None = Field(default=None, ge=0, le=2)
    vector_top_k: int | None = Field(default=None, ge=1, le=100)
    fts_top_k: int | None = Field(default=None, ge=1, le=100)
    final_top_k: int | None = Field(default=None, ge=1, le=50)
    rerank_enabled: bool | None = None
    similarity_threshold: float | None = Field(default=None, ge=0.0, le=1.0)


async def _get_or_create(
    session: AsyncSession, user_id: UUID
) -> UserModelSettings:
    model_settings = await session.scalar(
        select(UserModelSettings).where(UserModelSettings.user_id == user_id)
    )
    if model_settings is None:
        model_settings = UserModelSettings(user_id=user_id)
        session.add(model_settings)
        await session.commit()
    return model_settings


@router.get("", response_model=ModelSettingsPublic)
async def get_model_settings(
    session: SessionDependency, current_user: CurrentUser
) -> UserModelSettings:
    return await _get_or_create(session, current_user.id)


@router.put("", response_model=ModelSettingsPublic)
async def update_model_settings(
    payload: ModelSettingsUpdate,
    session: SessionDependency,
    current_user: CurrentUser,
) -> UserModelSettings:
    model_settings = await _get_or_create(session, current_user.id)
    for field_name in payload.model_fields_set:
        value = getattr(payload, field_name)
        if field_name != "rerank_model" and value is None:
            continue
        setattr(model_settings, field_name, value)
    await session.commit()
    return model_settings
