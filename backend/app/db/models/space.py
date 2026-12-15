from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, BigId, DateTime6, SoftDeleteMixin, TimestampMixin


class MemorySpace(TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "memory_spaces"

    owner_user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id"), nullable=False, index=True)
    deceased_name: Mapped[str] = mapped_column(String(50), nullable=False)
    # 사용자가 정한 호칭 (UI에서 "고인" 대신 우선 사용)
    deceased_nickname: Mapped[str | None] = mapped_column(String(50))
    relation: Mapped[str] = mapped_column(String(30), nullable=False)
    # 고인이 사용자를 부르던 호칭
    how_deceased_called_user: Mapped[str | None] = mapped_column(String(50))
    birth_date: Mapped[date | None] = mapped_column(Date)
    death_date: Mapped[date | None] = mapped_column(Date)
    profile_image_key: Mapped[str | None] = mapped_column(String(512))
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active"
    )  # active/archived/deleting
    llm_provider_override: Mapped[str | None] = mapped_column(String(20))
    face_clustering_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # (Opt-in) 외부 비전 LLM으로 사진 장면 설명 생성 (CLAUDE.md 2.3)
    photo_caption_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # F-12 금지 주제 (페르소나가 꺼내지 않을 주제 목록)
    forbidden_topics: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    consent_agreed_at: Mapped[datetime] = mapped_column(DateTime6, nullable=False)
    consent_version: Mapped[str] = mapped_column(String(20), nullable=False, default="2026-01")


class SpaceMember(TimestampMixin, Base):
    __tablename__ = "space_members"
    __table_args__ = (UniqueConstraint("space_id", "user_id", name="uq_space_members_space_user"),)

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(BigId, ForeignKey("users.id"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(10), nullable=False)  # owner/editor/viewer
