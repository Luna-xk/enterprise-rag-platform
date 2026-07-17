from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rag_api.auth.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from rag_api.core.config import get_settings
from rag_api.core.models import RefreshToken, User


class EmailAlreadyRegisteredError(ValueError):
    pass


class InvalidCredentialsError(ValueError):
    pass


class InvalidRefreshTokenError(ValueError):
    pass


def normalize_email(email: str) -> str:
    return email.strip().lower()


def resolve_role_for_email(email: str) -> str:
    admin_emails = {
        item.strip().lower()
        for item in get_settings().admin_emails.split(",")
        if item.strip()
    }
    return "admin" if normalize_email(email) in admin_emails else "user"


def _new_token_pair(user: User) -> tuple[str, str, RefreshToken]:
    access_token = create_access_token(user.id, user.email)
    refresh_token, expires_at = create_refresh_token(user.id)
    record = RefreshToken(
        user_id=user.id,
        token_digest=hash_refresh_token(refresh_token),
        expires_at=expires_at,
    )
    return access_token, refresh_token, record


async def register_user(
    session: AsyncSession, email: str, password: str
) -> tuple[User, str, str]:
    normalized = normalize_email(email)
    existing = await session.scalar(select(User).where(User.email == normalized))
    if existing is not None:
        raise EmailAlreadyRegisteredError

    user = User(
        email=normalized,
        password_hash=hash_password(password),
        role=resolve_role_for_email(normalized),
    )
    session.add(user)
    await session.flush()
    access_token, refresh_token, record = _new_token_pair(user)
    session.add(record)
    await session.commit()
    return user, access_token, refresh_token


async def login_user(
    session: AsyncSession, email: str, password: str
) -> tuple[User, str, str]:
    user = await session.scalar(
        select(User).where(
            User.email == normalize_email(email),
            User.is_active.is_(True),
        )
    )
    if user is None or not verify_password(password, user.password_hash):
        raise InvalidCredentialsError

    access_token, refresh_token, record = _new_token_pair(user)
    session.add(record)
    await session.commit()
    return user, access_token, refresh_token


async def rotate_refresh_token(
    session: AsyncSession, token: str
) -> tuple[User, str, str]:
    try:
        payload = decode_token(token, "refresh")
        user_id = UUID(str(payload["sub"]))
    except (TokenError, ValueError, KeyError) as error:
        raise InvalidRefreshTokenError from error

    now = datetime.now(UTC)
    record = await session.scalar(
        select(RefreshToken).where(
            RefreshToken.user_id == user_id,
            RefreshToken.token_digest == hash_refresh_token(token),
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > now,
        )
    )
    user = await session.get(User, user_id)
    if record is None or user is None or not user.is_active:
        raise InvalidRefreshTokenError

    record.revoked_at = now
    access_token, refresh_token, replacement = _new_token_pair(user)
    session.add(replacement)
    await session.commit()
    return user, access_token, refresh_token


async def revoke_refresh_token(session: AsyncSession, token: str) -> None:
    record = await session.scalar(
        select(RefreshToken).where(
            RefreshToken.token_digest == hash_refresh_token(token),
            RefreshToken.revoked_at.is_(None),
        )
    )
    if record is not None:
        record.revoked_at = datetime.now(UTC)
        await session.commit()


async def user_from_access_token(session: AsyncSession, token: str) -> User:
    try:
        payload = decode_token(token, "access")
        user_id = UUID(str(payload["sub"]))
    except (TokenError, ValueError, KeyError) as error:
        raise InvalidCredentialsError from error

    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise InvalidCredentialsError
    return user


class PasswordMismatchError(ValueError):
    pass


async def change_password(
    session: AsyncSession,
    user: User,
    current_password: str,
    new_password: str,
) -> None:
    if not verify_password(current_password, user.password_hash):
        raise PasswordMismatchError
    user.password_hash = hash_password(new_password)
    await session.commit()
