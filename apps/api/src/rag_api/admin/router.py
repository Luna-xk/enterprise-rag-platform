from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr
from sqlalchemy import func, select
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


class AdminUserUpdate(BaseModel):
    role: Literal["admin", "user"] | None = None
    is_active: bool | None = None


@router.get("/users", response_model=list[AdminUserPublic])
async def list_users(
    session: SessionDependency,
    _: AdminUser,
) -> list[User]:
    return list(
        (await session.scalars(select(User).order_by(User.created_at.desc()))).all()
    )


@router.patch("/users/{user_id}", response_model=AdminUserPublic)
async def update_user(
    user_id: UUID,
    payload: AdminUserUpdate,
    session: SessionDependency,
    admin: AdminUser,
) -> User:
    if payload.role is None and payload.is_active is None:
        raise HTTPException(status_code=422, detail="No fields to update")

    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    if user.id == admin.id:
        if payload.is_active is False:
            raise HTTPException(
                status_code=400, detail="Cannot deactivate your own account"
            )
        if payload.role == "user":
            raise HTTPException(
                status_code=400, detail="Cannot demote your own admin role"
            )

    if payload.role is not None and payload.role != user.role:
        if user.role == "admin" and payload.role == "user":
            admin_count = await session.scalar(
                select(func.count())
                .select_from(User)
                .where(User.role == "admin", User.is_active.is_(True))
            )
            if int(admin_count or 0) <= 1:
                raise HTTPException(
                    status_code=400,
                    detail="Cannot demote the last active admin",
                )
        user.role = payload.role

    if payload.is_active is not None and payload.is_active != user.is_active:
        if user.role == "admin" and payload.is_active is False:
            admin_count = await session.scalar(
                select(func.count())
                .select_from(User)
                .where(User.role == "admin", User.is_active.is_(True))
            )
            if int(admin_count or 0) <= 1:
                raise HTTPException(
                    status_code=400,
                    detail="Cannot deactivate the last active admin",
                )
        user.is_active = payload.is_active

    await session.commit()
    await session.refresh(user)
    return user
