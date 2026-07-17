from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rag_api.auth.router import require_admin
from rag_api.core.database import get_session
from rag_api.core.models import User

router = APIRouter(prefix="/api/admin", tags=["admin"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
AdminUser = Annotated[User, Depends(require_admin)]


class AdminUserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    role: str
    is_active: bool


@router.get("/users", response_model=list[AdminUserPublic])
async def list_users(
    session: SessionDependency,
    _: AdminUser,
) -> list[User]:
    return list(
        (await session.scalars(select(User).order_by(User.created_at.desc()))).all()
    )
