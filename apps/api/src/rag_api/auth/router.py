from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from rag_api.auth.schemas import (
    ChangePasswordRequest,
    Credentials,
    TokenResponse,
    UserPublic,
)
from rag_api.auth.security import clear_refresh_cookie, set_refresh_cookie
from rag_api.auth.service import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    PasswordMismatchError,
    change_password,
    login_user,
    register_user,
    revoke_refresh_token,
    rotate_refresh_token,
    user_from_access_token,
)
from rag_api.core.config import Settings, get_settings
from rag_api.core.database import get_session
from rag_api.core.models import User

router = APIRouter(prefix="/api/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]


def _secure_cookie(settings: Settings) -> bool:
    return settings.app_env != "development"


def _token_response(user: User, access_token: str) -> TokenResponse:
    return TokenResponse(
        access_token=access_token,
        user=UserPublic.model_validate(user),
    )


async def get_current_user(
    session: SessionDependency,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer)
    ],
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Invalid access token")
    try:
        return await user_from_access_token(session, credentials.credentials)
    except InvalidCredentialsError as error:
        raise HTTPException(
            status_code=401, detail="Invalid access token"
        ) from error


async def require_admin(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


@router.post(
    "/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED
)
async def register(
    payload: Credentials,
    response: Response,
    session: SessionDependency,
    settings: SettingsDependency,
) -> TokenResponse:
    try:
        user, access_token, refresh_token = await register_user(
            session, str(payload.email), payload.password
        )
    except EmailAlreadyRegisteredError as error:
        raise HTTPException(
            status_code=409, detail="Email already registered"
        ) from error
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=409, detail="Email already registered"
        ) from error
    set_refresh_cookie(response, refresh_token, _secure_cookie(settings))
    return _token_response(user, access_token)


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: Credentials,
    response: Response,
    session: SessionDependency,
    settings: SettingsDependency,
) -> TokenResponse:
    try:
        user, access_token, refresh_token = await login_user(
            session, str(payload.email), payload.password
        )
    except InvalidCredentialsError as error:
        raise HTTPException(
            status_code=401, detail="Invalid email or password"
        ) from error
    set_refresh_cookie(response, refresh_token, _secure_cookie(settings))
    return _token_response(user, access_token)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    response: Response,
    session: SessionDependency,
    settings: SettingsDependency,
    refresh_token: Annotated[str | None, Cookie()] = None,
) -> TokenResponse:
    if refresh_token is None:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    try:
        user, access_token, replacement = await rotate_refresh_token(
            session, refresh_token
        )
    except InvalidRefreshTokenError as error:
        raise HTTPException(
            status_code=401, detail="Invalid refresh token"
        ) from error
    set_refresh_cookie(response, replacement, _secure_cookie(settings))
    return _token_response(user, access_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    session: SessionDependency,
    settings: SettingsDependency,
    refresh_token: Annotated[str | None, Cookie()] = None,
) -> None:
    if refresh_token is not None:
        await revoke_refresh_token(session, refresh_token)
    clear_refresh_cookie(response, _secure_cookie(settings))


@router.get("/me", response_model=UserPublic)
async def me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    return current_user


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password_endpoint(
    payload: ChangePasswordRequest,
    session: SessionDependency,
    current_user: Annotated[User, Depends(get_current_user)],
) -> None:
    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=422, detail="New password must differ from current password"
        )
    try:
        await change_password(
            session,
            current_user,
            payload.current_password,
            payload.new_password,
        )
    except PasswordMismatchError as error:
        raise HTTPException(
            status_code=400, detail="Current password is incorrect"
        ) from error
