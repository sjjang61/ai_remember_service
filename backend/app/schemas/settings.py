from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class MeRead(BaseModel):
    id: int
    email: str
    nickname: str
    is_admin: bool


class SettingsRead(BaseModel):
    nickname: str
    daily_limit_minutes: int
    anniversary_notifications: bool
    font_scale: int


class SettingsUpdate(BaseModel):
    nickname: str | None = Field(default=None, min_length=1, max_length=50)
    daily_limit_minutes: int | None = Field(default=None, ge=5, le=240)
    anniversary_notifications: bool | None = None
    font_scale: int | None = Field(default=None, ge=80, le=160)


class LLMSettingItem(BaseModel):
    scope: Literal["global", "space"] = "global"
    scope_id: int = 0
    task: Literal["persona_chat", "style_analysis", "memory_summary", "safety_check", "embedding"]
    provider: Literal["claude", "openai", "gemini", "fake"]
    model: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)


class LLMSettingsRead(BaseModel):
    available_providers: list[str]
    default_provider: str
    fallback_order: list[str]
    env_routing: dict[str, str]
    overrides: list[LLMSettingItem]


class LLMSettingsUpdate(BaseModel):
    overrides: list[LLMSettingItem]
