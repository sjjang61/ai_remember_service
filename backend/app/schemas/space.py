from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.core.timeutil import UTCDateTime

CONSENT_VERSION = "2026-01"


class ConsentIn(BaseModel):
    """CLAUDE.md 2.2 동의 체크. 모두 true여야 공간 생성 가능."""

    own_records_only: bool = Field(description="본인이 당사자인 대화/사진만 업로드합니다")
    relation_confirmed: bool = Field(description="고인과의 관계 및 자료 사용 권한을 확인합니다")
    no_known_refusal: bool = Field(description="고인이 생전에 이런 이용을 거부한 의사를 알지 못합니다")
    understands_ai: bool = Field(description="대화는 AI가 기록을 바탕으로 재구성한 것임을 이해합니다")


class SpaceCreate(BaseModel):
    deceased_name: str = Field(min_length=1, max_length=50)
    deceased_nickname: str | None = Field(default=None, max_length=50)
    relation: str = Field(min_length=1, max_length=30)
    how_deceased_called_user: str | None = Field(default=None, max_length=50)
    birth_date: date | None = None
    death_date: date | None = None
    consent: ConsentIn

    @model_validator(mode="after")
    def _check(self) -> SpaceCreate:
        if self.birth_date and self.death_date and self.birth_date > self.death_date:
            raise ValueError("생년월일이 떠나신 날보다 늦을 수 없습니다.")
        return self


class SpaceUpdate(BaseModel):
    deceased_name: str | None = Field(default=None, max_length=50)
    deceased_nickname: str | None = Field(default=None, max_length=50)
    relation: str | None = Field(default=None, max_length=30)
    how_deceased_called_user: str | None = Field(default=None, max_length=50)
    birth_date: date | None = None
    death_date: date | None = None
    profile_image_key: str | None = None
    llm_provider_override: Literal["claude", "openai", "gemini"] | None = None
    forbidden_topics: list[str] | None = Field(default=None, max_length=50)
    face_clustering_opt_in: bool | None = None
    photo_caption_opt_in: bool | None = None  # 외부 비전 LLM 장면 설명 동의 (owner만)


class SpaceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    deceased_name: str
    deceased_nickname: str | None
    relation: str
    how_deceased_called_user: str | None
    birth_date: date | None
    death_date: date | None
    profile_image_url: str | None = None
    status: str
    llm_provider_override: str | None
    forbidden_topics: list[str]
    face_clustering_opt_in: bool
    photo_caption_opt_in: bool = False
    my_role: str = "viewer"
    created_at: UTCDateTime
    pending_deletion_requests: int = 0

    @property
    def display_name(self) -> str:
        return self.deceased_nickname or self.deceased_name


class MemberCreate(BaseModel):
    email: EmailStr
    role: Literal["editor", "viewer"] = "viewer"


class MemberRead(BaseModel):
    user_id: int
    nickname: str
    role: str


class DeletionRead(BaseModel):
    id: int
    status: str
    scheduled_purge_at: UTCDateTime | None
    message: str


class FarewellCreate(BaseModel):
    content: str = Field(min_length=1, max_length=20000)
    archive_space: bool = False


class FarewellRead(BaseModel):
    id: int
    content: str
    created_at: UTCDateTime
    space_status: str
