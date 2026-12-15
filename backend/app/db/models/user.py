from __future__ import annotations

from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, SoftDeleteMixin, TimestampMixin


class User(TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    nickname: Mapped[str] = mapped_column(String(50), nullable=False)
    oauth_provider: Mapped[str | None] = mapped_column(String(20))
    oauth_sub: Mapped[str | None] = mapped_column(String(255))
    birth_year: Mapped[int | None] = mapped_column(Integer)
    daily_limit_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    anniversary_notifications: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    font_scale: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
