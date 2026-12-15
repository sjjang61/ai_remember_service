from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.crypto import EncryptedText
from app.db.base import Base, BigId, DateTime6, TimestampMixin


class Upload(TimestampMixin, Base):
    __tablename__ = "uploads"

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False, index=True)
    uploaded_by: Mapped[int] = mapped_column(BigId, ForeignKey("users.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)  # chat/photo/zip
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )  # pending/processing/needs_mapping/done/failed
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    detected_format: Mapped[str | None] = mapped_column(String(30))
    error_message: Mapped[str | None] = mapped_column(Text)


class ChatParticipant(TimestampMixin, Base):
    __tablename__ = "chat_participants"
    __table_args__ = (UniqueConstraint("upload_id", "raw_name", name="uq_chat_participants_upload_name"),)

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False, index=True)
    upload_id: Mapped[int] = mapped_column(BigId, ForeignKey("uploads.id"), nullable=False)
    raw_name: Mapped[str] = mapped_column(String(100), nullable=False)
    message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mapped_role: Mapped[str | None] = mapped_column(String(10))  # deceased/user/other, None=미지정


class ConversationThread(TimestampMixin, Base):
    __tablename__ = "conversation_threads"

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False, index=True)
    upload_id: Mapped[int] = mapped_column(BigId, ForeignKey("uploads.id"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime6, nullable=False)
    ended_at: Mapped[datetime] = mapped_column(DateTime6, nullable=False)
    message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary: Mapped[str | None] = mapped_column(EncryptedText)


class Message(TimestampMixin, Base):
    """원본 대화 메시지. mapped_role=other 화자의 메시지는 저장하지 않는다 (CLAUDE.md 2.3)."""

    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_space_sent", "space_id", "sent_at"),)

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False)
    upload_id: Mapped[int] = mapped_column(BigId, ForeignKey("uploads.id"), nullable=False, index=True)
    speaker_role: Mapped[str] = mapped_column(String(10), nullable=False)  # deceased/user
    sent_at: Mapped[datetime] = mapped_column(DateTime6, nullable=False)
    content: Mapped[str] = mapped_column(EncryptedText, nullable=False)
    content_type: Mapped[str] = mapped_column(String(10), nullable=False, default="text")
    thread_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("conversation_threads.id"), index=True)
