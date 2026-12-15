from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.timeutil import UTCDateTime

CHAT_EXT = (".txt", ".csv", ".xml")
PHOTO_EXT = (".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp")
ZIP_EXT = (".zip",)


class PresignCreate(BaseModel):
    kind: Literal["chat", "photo", "zip"]
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(default="application/octet-stream", max_length=100)
    size_bytes: int = Field(ge=1)


class PresignRead(BaseModel):
    upload_id: int
    upload_url: str
    method: str = "PUT"
    headers: dict[str, str]
    expires_in: int


class UploadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    original_filename: str
    size_bytes: int
    status: str
    progress: int
    detected_format: str | None
    error_message: str | None
    created_at: UTCDateTime


class ParticipantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    upload_id: int
    raw_name: str
    message_count: int
    mapped_role: str | None
    preview: list[str] = []


class ParticipantMapping(BaseModel):
    participant_id: int
    mapped_role: Literal["deceased", "user", "other"]


class ParticipantsUpdate(BaseModel):
    upload_id: int
    mappings: list[ParticipantMapping] = Field(min_length=1)


class AnalysisRead(BaseModel):
    uploads: list[UploadRead]
    message_count: int
    photo_count: int
    event_count: int
    persona_ready: bool
    needs_mapping: list[int]
