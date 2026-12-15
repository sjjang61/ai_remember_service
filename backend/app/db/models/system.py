from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, BigId, DateTime6, TimestampMixin


class LLMSetting(TimestampMixin, Base):
    __tablename__ = "llm_settings"
    __table_args__ = (UniqueConstraint("scope", "scope_id", "task", name="uq_llm_settings_scope_task"),)

    scope: Mapped[str] = mapped_column(String(10), nullable=False)  # global/space
    scope_id: Mapped[int] = mapped_column(BigId, nullable=False, default=0)  # global은 0
    task: Mapped[str] = mapped_column(String(30), nullable=False)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    model: Mapped[str | None] = mapped_column(String(100))
    params_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class DeletionRequest(TimestampMixin, Base):
    __tablename__ = "deletion_requests"

    # 공간이 hard delete 되어도 기록은 남아야 하므로 FK를 걸지 않는다
    space_id: Mapped[int] = mapped_column(BigId, nullable=False, index=True)
    requested_by: Mapped[int] = mapped_column(BigId, ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )  # pending/awaiting_owner/processing/done/failed
    scheduled_purge_at: Mapped[datetime | None] = mapped_column(DateTime6)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime6)


class AuditLog(TimestampMixin, Base):
    __tablename__ = "audit_logs"

    actor_user_id: Mapped[int | None] = mapped_column(BigId, index=True)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    target_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_id: Mapped[int | None] = mapped_column(BigId)
    ip: Mapped[str | None] = mapped_column(String(45))
    meta_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
