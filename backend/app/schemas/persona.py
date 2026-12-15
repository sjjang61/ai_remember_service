from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.core.timeutil import UTCDateTime


class PersonaExampleRead(BaseModel):
    id: int
    context_text: str
    response_text: str
    situation_tag: str


class PersonaRead(BaseModel):
    version: int
    stats: dict[str, Any]
    profile: dict[str, Any]
    user_edited: dict[str, Any] | None
    effective: dict[str, Any]
    analyzed_at: UTCDateTime | None
    examples: list[PersonaExampleRead]


class PersonaUpdate(BaseModel):
    """사용자가 직접 교정한 말투 정보 (F-12). profile_json 위에 덮어써서 사용된다."""

    how_calls_user: list[str] | None = Field(default=None, max_length=10)
    self_reference: list[str] | None = Field(default=None, max_length=10)
    speech_style: str | None = Field(default=None, max_length=500)
    personality: str | None = Field(default=None, max_length=500)
    catchphrases: list[str] | None = Field(default=None, max_length=30)
    emoji: list[str] | None = Field(default=None, max_length=20)
    laugh_style: str | None = Field(default=None, max_length=50)
    interests: list[str] | None = Field(default=None, max_length=20)
    affection_expression: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=1000)
    removed_example_ids: list[int] | None = None
