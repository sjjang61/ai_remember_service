from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.crypto import EncryptedText
from app.db.base import Base, BigId, DateTime6, TimestampMixin


class PersonaProfile(TimestampMixin, Base):
    __tablename__ = "persona_profiles"

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), unique=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    stats_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    profile_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    user_edited_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime6)


class PersonaExample(TimestampMixin, Base):
    __tablename__ = "persona_examples"

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False, index=True)
    context_text: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    response_text: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    situation_tag: Mapped[str] = mapped_column(String(20), nullable=False, default="general")
