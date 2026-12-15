from __future__ import annotations

import secrets

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, UnauthorizedError
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.db.models import User
from app.schemas.auth import TokenPair


def _tokens(user: User) -> TokenPair:
    return TokenPair(
        access_token=create_token(user.id, "access"),
        refresh_token=create_token(user.id, "refresh"),
    )


async def signup(
    db: AsyncSession, email: str, password: str, nickname: str, birth_year: int | None
) -> TokenPair:
    email = email.lower()
    if (await db.execute(select(User.id).where(User.email == email))).first():
        raise ConflictError("이미 가입된 이메일입니다.", code="EMAIL_TAKEN")
    user = User(
        email=email,
        password_hash=hash_password(password),
        nickname=nickname,
        birth_year=birth_year,
        daily_limit_minutes=get_settings().default_daily_limit_minutes,
    )
    db.add(user)
    await db.commit()
    return _tokens(user)


async def login(db: AsyncSession, email: str, password: str) -> TokenPair:
    user = (
        await db.execute(select(User).where(User.email == email.lower(), User.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if not user or not user.password_hash or not verify_password(password, user.password_hash):
        raise UnauthorizedError("이메일 또는 비밀번호가 올바르지 않습니다.", code="INVALID_CREDENTIALS")
    return _tokens(user)


async def refresh(db: AsyncSession, refresh_token: str) -> TokenPair:
    try:
        uid = decode_token(refresh_token, "refresh")
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("다시 로그인해 주세요.", code="INVALID_TOKEN") from exc
    user = await db.get(User, uid)
    if not user or user.deleted_at is not None:
        raise UnauthorizedError("다시 로그인해 주세요.", code="INVALID_TOKEN")
    return _tokens(user)


async def _fetch_oauth_identity(provider: str, code: str, redirect_uri: str) -> tuple[str, str, str]:
    """(sub, email, nickname) 반환."""
    s = get_settings()
    async with httpx.AsyncClient(timeout=10) as client:
        if provider == "kakao":
            tok = await client.post(
                "https://kauth.kakao.com/oauth/token",
                data={
                    "grant_type": "authorization_code",
                    "client_id": s.oauth_kakao_client_id,
                    "client_secret": s.oauth_kakao_client_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
            tok.raise_for_status()
            me = await client.get(
                "https://kapi.kakao.com/v2/user/me",
                headers={"Authorization": f"Bearer {tok.json()['access_token']}"},
            )
            me.raise_for_status()
            data = me.json()
            acct = data.get("kakao_account", {})
            return (
                str(data["id"]),
                acct.get("email") or f"kakao_{data['id']}@oauth.local",
                (acct.get("profile") or {}).get("nickname") or "사용자",
            )
        if provider == "google":
            tok = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "grant_type": "authorization_code",
                    "client_id": s.oauth_google_client_id,
                    "client_secret": s.oauth_google_client_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
            tok.raise_for_status()
            info = await client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {tok.json()['access_token']}"},
            )
            info.raise_for_status()
            d = info.json()
            return (
                str(d["sub"]),
                d.get("email") or f"google_{d['sub']}@oauth.local",
                d.get("name") or "사용자",
            )
    raise AppError("지원하지 않는 로그인 방식입니다.", code="OAUTH_PROVIDER_UNSUPPORTED")


async def oauth_login(db: AsyncSession, provider: str, code: str, redirect_uri: str) -> TokenPair:
    try:
        sub, email, nickname = await _fetch_oauth_identity(provider, code, redirect_uri)
    except httpx.HTTPError as exc:
        raise UnauthorizedError("소셜 로그인에 실패했습니다.", code="OAUTH_FAILED") from exc
    user = (
        await db.execute(select(User).where(User.oauth_provider == provider, User.oauth_sub == sub))
    ).scalar_one_or_none()
    if user is None:
        existing = (await db.execute(select(User).where(User.email == email.lower()))).scalar_one_or_none()
        if existing:
            raise ConflictError("같은 이메일로 가입된 계정이 있습니다.", code="EMAIL_TAKEN")
        user = User(
            email=email.lower(),
            password_hash=None,
            nickname=nickname[:50],
            oauth_provider=provider,
            oauth_sub=sub,
            daily_limit_minutes=get_settings().default_daily_limit_minutes,
        )
        db.add(user)
        await db.commit()
    return _tokens(user)


def new_state() -> str:
    return secrets.token_urlsafe(16)
