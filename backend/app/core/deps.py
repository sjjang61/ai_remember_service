from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import decode_token
from app.db.models import User
from app.db.session import get_db
from app.llm.registry import LLMRegistry, get_llm_registry
from app.storage.s3 import ObjectStorage, get_storage
from app.vector.store import VectorStore, get_vector_store

_bearer = HTTPBearer(auto_error=False)

DB = Annotated[AsyncSession, Depends(get_db)]
LLM = Annotated[LLMRegistry, Depends(get_llm_registry)]
Storage = Annotated[ObjectStorage, Depends(get_storage)]
Vectors = Annotated[VectorStore, Depends(get_vector_store)]


async def get_current_user(
    db: DB, cred: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> User:
    if cred is None:
        raise UnauthorizedError("로그인이 필요합니다.", code="UNAUTHORIZED")
    try:
        uid = decode_token(cred.credentials, "access")
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("로그인이 만료되었습니다.", code="TOKEN_EXPIRED") from exc
    user = await db.get(User, uid)
    if user is None or user.deleted_at is not None or user.status != "active":
        raise UnauthorizedError("로그인이 필요합니다.", code="UNAUTHORIZED")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise ForbiddenError("관리자만 접근할 수 있습니다.", code="ADMIN_ONLY")
    return user


Admin = Annotated[User, Depends(get_admin)]
