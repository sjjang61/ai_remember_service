"""비밀번호 해시(argon2) 및 JWT 발급/검증."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import jwt
from passlib.context import CryptContext

from app.core.config import get_settings

_pwd = CryptContext(schemes=["argon2"], deprecated="auto")
_ALG = "HS256"
TokenType = Literal["access", "refresh"]


def hash_password(password: str) -> str:
    return str(_pwd.hash(password))


def verify_password(password: str, hashed: str) -> bool:
    return bool(_pwd.verify(password, hashed))


def create_token(user_id: int, token_type: TokenType) -> str:
    s = get_settings()
    delta = (
        timedelta(minutes=s.access_token_expire_minutes)
        if token_type == "access"
        else timedelta(days=s.refresh_token_expire_days)
    )
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "type": token_type, "iat": now, "exp": now + delta}
    return jwt.encode(payload, s.secret_key, algorithm=_ALG)


def decode_token(token: str, expected: TokenType) -> int:
    payload: dict[str, Any] = jwt.decode(token, get_settings().secret_key, algorithms=[_ALG])
    if payload.get("type") != expected:
        raise jwt.InvalidTokenError("wrong token type")
    return int(payload["sub"])
