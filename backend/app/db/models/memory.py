from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.crypto import EncryptedText
from app.db.base import Base, BigId, DateTime6, TimestampMixin


class Photo(TimestampMixin, Base):
    __tablename__ = "photos"
    __table_args__ = (
        Index("ix_photos_space_taken", "space_id", "taken_at"),
        UniqueConstraint("space_id", "storage_key", name="uq_photos_space_key"),
    )

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False)
    upload_id: Mapped[int] = mapped_column(BigId, ForeignKey("uploads.id"), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    thumb_key: Mapped[str | None] = mapped_column(String(512))
    original_filename: Mapped[str | None] = mapped_column(String(255))
    taken_at: Mapped[datetime | None] = mapped_column(DateTime6)  # naive UTC
    tz_offset_minutes: Mapped[int | None] = mapped_column(Integer)
    date_confidence: Mapped[str] = mapped_column(
        String(10), nullable=False, default="high"
    )  # high/medium/low
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    place_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("places.id"))
    device: Mapped[str | None] = mapped_column(String(100))
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    hash_phash: Mapped[str | None] = mapped_column(String(32), index=True)  # 유사 사진 참고용
    # 중복 업로드 판정은 바이트 동일성으로만 (연사 등 유사 사진을 잃지 않도록)
    content_sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    # 사진 내용 분석 (CLAUDE.md 8.3-4): 로컬 CLIP 색인 시각, (Opt-in) 장면 설명
    caption: Mapped[str | None] = mapped_column(EncryptedText)
    content_indexed_at: Mapped[datetime | None] = mapped_column(DateTime6)
    captioned_at: Mapped[datetime | None] = mapped_column(DateTime6)


class Place(TimestampMixin, Base):
    __tablename__ = "places"
    __table_args__ = (UniqueConstraint("lat_r", "lng_r", name="uq_places_latlng"),)

    lat_r: Mapped[float] = mapped_column(Float, nullable=False)
    lng_r: Mapped[float] = mapped_column(Float, nullable=False)
    address: Mapped[str | None] = mapped_column(String(255))
    place_name: Mapped[str | None] = mapped_column(String(255))
    region_1depth: Mapped[str | None] = mapped_column(String(50))
    region_2depth: Mapped[str | None] = mapped_column(String(50))
    country: Mapped[str | None] = mapped_column(String(50))
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="kakao")


class MemoryEvent(TimestampMixin, Base):
    __tablename__ = "memory_events"
    __table_args__ = (Index("ix_memory_events_space_start", "space_id", "start_at"),)

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str | None] = mapped_column(String(1000))
    start_at: Mapped[datetime] = mapped_column(DateTime6, nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime6, nullable=False)
    place_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("places.id"))
    # 사용자가 교정한 장소명 (places는 좌표 캐시로 여러 공간이 공유하므로 직접 수정하지 않는다)
    place_name_override: Mapped[str | None] = mapped_column(String(255))
    center_lat: Mapped[float | None] = mapped_column(Float)
    center_lng: Mapped[float | None] = mapped_column(Float)
    event_type: Mapped[str] = mapped_column(String(12), nullable=False, default="daily")
    cover_photo_id: Mapped[int | None] = mapped_column(BigId, ForeignKey("photos.id"))
    is_user_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 클러스터 결과 식별용(멱등 재생성에 사용): 소속 사진 id 해시
    cluster_key: Mapped[str | None] = mapped_column(String(64), index=True)


class EventPhoto(TimestampMixin, Base):
    __tablename__ = "event_photos"
    __table_args__ = (UniqueConstraint("event_id", "photo_id", name="uq_event_photos"),)

    event_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_events.id"), nullable=False, index=True)
    photo_id: Mapped[int] = mapped_column(BigId, ForeignKey("photos.id"), nullable=False, index=True)


class EventThread(TimestampMixin, Base):
    __tablename__ = "event_threads"
    __table_args__ = (UniqueConstraint("event_id", "thread_id", name="uq_event_threads"),)

    event_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_events.id"), nullable=False, index=True)
    thread_id: Mapped[int] = mapped_column(BigId, ForeignKey("conversation_threads.id"), nullable=False)


class Person(TimestampMixin, Base):
    __tablename__ = "persons"

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(50), nullable=False)
    relation: Mapped[str | None] = mapped_column(String(30))
    face_cluster_id: Mapped[int | None] = mapped_column(Integer)


class FaceEmbedding(TimestampMixin, Base):
    """(Opt-in, v1.1) 얼굴 임베딩. 메모리 공간 밖으로 절대 공유·재사용 금지 (CLAUDE.md 2.3)."""

    __tablename__ = "face_embeddings"

    space_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_spaces.id"), nullable=False, index=True)
    photo_id: Mapped[int] = mapped_column(BigId, ForeignKey("photos.id"), nullable=False)
    bbox_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    embedding_ref: Mapped[str] = mapped_column(String(100), nullable=False)
    cluster_id: Mapped[int | None] = mapped_column(Integer)


class EventCompanion(TimestampMixin, Base):
    __tablename__ = "event_companions"
    __table_args__ = (UniqueConstraint("event_id", "person_id", name="uq_event_companions"),)

    event_id: Mapped[int] = mapped_column(BigId, ForeignKey("memory_events.id"), nullable=False, index=True)
    person_id: Mapped[int] = mapped_column(BigId, ForeignKey("persons.id"), nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False)  # face/chat/manual
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
