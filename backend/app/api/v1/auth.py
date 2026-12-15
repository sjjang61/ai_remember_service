from __future__ import annotations

from typing import Literal

from fastapi import APIRouter

from app.core.deps import DB
from app.schemas.auth import LoginCreate, OAuthCreate, RefreshCreate, SignupCreate, TokenPair
from app.services import auth as svc

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", response_model=TokenPair, status_code=201)
async def signup(body: SignupCreate, db: DB) -> TokenPair:
    return await svc.signup(db, body.email, body.password, body.nickname, body.birth_year)


@router.post("/login", response_model=TokenPair)
async def login(body: LoginCreate, db: DB) -> TokenPair:
    return await svc.login(db, body.email, body.password)


@router.post("/refresh", response_model=TokenPair)
async def refresh(body: RefreshCreate, db: DB) -> TokenPair:
    return await svc.refresh(db, body.refresh_token)


@router.post("/oauth/{provider}", response_model=TokenPair)
async def oauth(provider: Literal["kakao", "google"], body: OAuthCreate, db: DB) -> TokenPair:
    return await svc.oauth_login(db, provider, body.code, body.redirect_uri)
