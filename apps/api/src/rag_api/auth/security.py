import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Response

from rag_api.core.config import Settings, get_settings

ACCESS_TOKEN_TTL = timedelta(minutes=15)
REFRESH_TOKEN_TTL = timedelta(days=30)
JWT_ALGORITHM = "HS256"

_password_hasher = PasswordHasher()


class TokenError(ValueError):
    pass


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def create_access_token(
    user_id: UUID, email: str, settings: Settings | None = None
) -> str:
    configured = settings or get_settings()
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "email": email,
            "type": "access",
            "iat": now,
            "exp": now + ACCESS_TOKEN_TTL,
        },
        configured.jwt_secret,
        algorithm=JWT_ALGORITHM,
    )


def create_refresh_token(
    user_id: UUID, settings: Settings | None = None
) -> tuple[str, datetime]:
    configured = settings or get_settings()
    now = datetime.now(UTC)
    expires_at = now + REFRESH_TOKEN_TTL
    token = jwt.encode(
        {
            "sub": str(user_id),
            "jti": str(uuid4()),
            "type": "refresh",
            "iat": now,
            "exp": expires_at,
        },
        configured.jwt_secret,
        algorithm=JWT_ALGORITHM,
    )
    return token, expires_at


def decode_token(
    token: str, expected_type: str, settings: Settings | None = None
) -> dict[str, Any]:
    configured = settings or get_settings()
    try:
        payload = jwt.decode(
            token, configured.jwt_secret, algorithms=[JWT_ALGORITHM]
        )
    except jwt.InvalidTokenError as error:
        raise TokenError("Invalid token") from error
    if payload.get("type") != expected_type or not payload.get("sub"):
        raise TokenError("Invalid token type")
    return payload


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def set_refresh_cookie(response: Response, token: str, secure: bool) -> None:
    response.set_cookie(
        "refresh_token",
        token,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/api/auth",
        max_age=int(REFRESH_TOKEN_TTL.total_seconds()),
    )


def clear_refresh_cookie(response: Response, secure: bool) -> None:
    response.delete_cookie(
        "refresh_token",
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/api/auth",
    )
