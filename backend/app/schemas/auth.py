from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class SignupCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    nickname: str = Field(min_length=1, max_length=50)
    birth_year: int | None = Field(default=None, ge=1900, le=2100)


class LoginCreate(BaseModel):
    email: EmailStr
    password: str


class RefreshCreate(BaseModel):
    refresh_token: str


class OAuthCreate(BaseModel):
    code: str
    redirect_uri: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
