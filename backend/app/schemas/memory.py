from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.core.timeutil import UTCDateTime


class PlaceRead(BaseModel):
    id: int
    label: str
    address: str | None
    place_name: str | None
    region_1depth: str | None
    region_2depth: str | None
    country: str | None


class PersonRead(BaseModel):
    id: int
    display_name: str
    relation: str | None


class CompanionRead(PersonRead):
    source: str
    confidence: float


class MemoryEventRead(BaseModel):
    id: int
    title: str
    summary: str | None
    start_at: UTCDateTime
    end_at: UTCDateTime
    event_type: str
    place: PlaceRead | None
    center_lat: float | None
    center_lng: float | None
    photo_count: int
    cover_thumb_url: str | None
    is_user_edited: bool


class PhotoRead(BaseModel):
    id: int
    thumb_url: str | None
    url: str
    taken_at: UTCDateTime | None
    date_confidence: str
    lat: float | None
    lng: float | None


class EventMessageRead(BaseModel):
    speaker_role: str
    sent_at: UTCDateTime
    content: str
    content_type: str


class MemoryEventDetail(MemoryEventRead):
    photos: list[PhotoRead]
    companions: list[CompanionRead]
    messages: list[EventMessageRead]


class TodayCardRead(BaseModel):
    """홈 "오늘의 기억 카드". kind=photo 는 추억 이벤트, kind=chat 은 그분이 남긴 실제 대화 한 줄."""

    kind: Literal["photo", "chat"]
    title: str
    date: UTCDateTime
    event_id: int | None
    thread_id: int | None
    thumb_url: str | None
    on_this_day: bool


class ThreadRead(BaseModel):
    id: int
    started_at: UTCDateTime
    ended_at: UTCDateTime
    messages: list[EventMessageRead]


class MemoryEventUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    summary: str | None = Field(default=None, max_length=1000)
    event_type: Literal["daily", "outing", "trip", "anniversary"] | None = None
    place_name: str | None = Field(default=None, max_length=255)
    companion_person_ids: list[int] | None = None


class MapPin(BaseModel):
    event_id: int
    lat: float
    lng: float
    title: str
    start_at: UTCDateTime
    event_type: str


class PersonUpsert(BaseModel):
    id: int | None = None
    display_name: str = Field(min_length=1, max_length=50)
    relation: str | None = Field(default=None, max_length=30)


class PersonsUpdate(BaseModel):
    persons: list[PersonUpsert]
