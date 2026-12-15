from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Date, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.crypto import EncryptedText
from app.db.base import Base, BigId, DateTime6, TimestampMixin


class ChatSession(TimestampMixin, Base):
    __tablename__ = "chat_sessions"

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id"), nullable=False, index=True)
    mode: Mapped[str] = mapped_column(String(10), nullable=False, default="free")  # free/recall/farewell
    event_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("memory_events.id"))
    # 지난 대화 목록용 요약 제목 (CLAUDE.md 9.4) — title_turn_id: 제목을 만들 때 반영한 마지막 턴
    title: Mapped[str | None] = mapped_column(EncryptedText)
    title_turn_id: Mapped[int | None] = mapped_column(BigId)
    started_at: Mapped[datetime] = mapped_column(DateTime6, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime6)
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime6)
    llm_provider: Mapped[str | None] = mapped_column(String(20))
    llm_model: Mapped[str | None] = mapped_column(String(100))


class ChatTurn(TimestampMixin, Base):
    __tablename__ = "chat_turns"
    __table_args__ = (Index("ix_chat_turns_session_id", "session_id", "id"),)

    session_id: Mapped[int] = mapped_column(BigId, ForeignKey("chat_sessions.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False)  # user/persona/system
    content: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    prompt_version: Mapped[str | None] = mapped_column(String(30))
    llm_provider: Mapped[str | None] = mapped_column(String(20))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    ref_event_ids_json: Mapped[list[int]] = mapped_column(JSON, nullable=False, default=list)
    # 말풍선 아래 인라인 사진 [{"photo_id", "event_id"}]
    ref_photos_json: Mapped[list[dict[str, int]] | None] = mapped_column(JSON)
    safety_flag: Mapped[str | None] = mapped_column(String(30))
    feedback: Mapped[str | None] = mapped_column(String(10))  # like/awkward


class ChatSessionSummary(TimestampMixin, Base):
    __tablename__ = "chat_session_summaries"

    session_id: Mapped[int] = mapped_column(BigId, ForeignKey("chat_sessions.id"), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    covers_until_turn_id: Mapped[int | None] = mapped_column(BigId)


class UserLifeUpdate(TimestampMixin, Base):
    __tablename__ = "user_life_updates"

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id"), nullable=False)
    content: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    mentioned_at: Mapped[datetime] = mapped_column(DateTime6, nullable=False)


class CrisisEvent(TimestampMixin, Base):
    __tablename__ = "crisis_events"

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id"), nullable=False, index=True)
    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False)
    turn_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("chat_turns.id"))
    level: Mapped[str] = mapped_column(String(10), nullable=False)  # low/medium/high
    detector: Mapped[str] = mapped_column(String(10), nullable=False)  # rule/model
    score: Mapped[float | None] = mapped_column(Float)
    handled_at: Mapped[datetime | None] = mapped_column(DateTime6)


class UsageDaily(TimestampMixin, Base):
    __tablename__ = "usage_daily"
    __table_args__ = (UniqueConstraint("user_id", "date", name="uq_usage_daily_user_date"),)

    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id"), nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    chat_minutes: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    turn_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class FarewellLetter(TimestampMixin, Base):
    __tablename__ = "farewell_letters"

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id"), nullable=False)
    content: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    exported_at: Mapped[datetime | None] = mapped_column(DateTime6)
    meta_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
