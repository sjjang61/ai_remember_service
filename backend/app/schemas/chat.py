from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.core.timeutil import UTCDateTime


class ChatSessionCreate(BaseModel):
    mode: Literal["free", "recall", "farewell"] = "free"
    event_id: int | None = None


class RefPhoto(BaseModel):
    photo_id: int
    event_id: int


class ChatTurnRead(BaseModel):
    id: int
    role: str
    content: str
    is_ai_generated: bool
    ref_event_ids: list[int]
    ref_photos: list[RefPhoto] = Field(default_factory=list)  # 말풍선 아래 인라인 사진
    safety_flag: str | None
    feedback: str | None
    created_at: UTCDateTime


class ChatSessionRead(BaseModel):
    id: int
    space_id: int
    mode: str
    event_id: int | None
    started_at: UTCDateTime
    ended_at: UTCDateTime | None
    ai_notice: str
    title: str | None = None  # 요약 제목 (생성 전이면 None)
    turn_count: int = 0  # 사용자·답장 메시지 수 (0이면 빈 대화)
    last_activity_at: UTCDateTime | None = None
    opening_turn: ChatTurnRead | None = None


class ChatMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class FeedbackCreate(BaseModel):
    value: Literal["like", "awkward"]


class UsageRead(BaseModel):
    date: str
    chat_minutes: float
    turn_count: int
    daily_limit_minutes: int
    over_limit: bool
    suggest_counseling: bool
