"""LLM 제공자 공통 인터페이스 (CLAUDE.md 7.2). 도메인 코드는 이 모듈의 타입에만 의존한다."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True)
class GenerationConfig:
    model: str | None = None  # None이면 provider 기본 모델
    temperature: float = 0.8
    max_tokens: int = 1024
    top_p: float | None = None
    stop: list[str] = field(default_factory=list)
    response_format: Literal["text", "json"] = "text"


@dataclass(frozen=True)
class ChatResult:
    content: str
    model: str
    provider: str
    input_tokens: int
    output_tokens: int
    finish_reason: str | None = None


@dataclass
class StreamUsage:
    """stream_chat 종료 후 제공자가 채워 넣는 사용량 (스트리밍은 str만 yield 하므로 별도 보관)."""

    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0


class LLMTask(StrEnum):
    PERSONA_CHAT = "persona_chat"  # 고인 페르소나 대화
    STYLE_ANALYSIS = "style_analysis"  # 말투 분석/요약
    MEMORY_SUMMARY = "memory_summary"  # 추억 이벤트 제목·요약 생성
    SAFETY_CHECK = "safety_check"  # 위기 신호 분류 (LLM 보조 판정)
    EMBEDDING = "embedding"
    IMAGE_CAPTION = "image_caption"  # (Opt-in) 사진 장면 설명 — 비전 지원 제공자만


class LLMError(Exception):
    """제공자 공통 예외의 기반."""


class LLMRateLimitError(LLMError):
    pass


class LLMTimeoutError(LLMError):
    pass


class LLMContentFilteredError(LLMError):
    pass


class LLMUnavailableError(LLMError):
    """5xx/네트워크 등 — fallback 대상."""


class LLMNotSupportedError(LLMError):
    """예: Claude 임베딩 미지원."""


def require_model(model: str | None, env_name: str) -> str:
    """모델 ID 는 코드에 두지 않고 환경변수로 받는다 (7.3). 비어 있으면 원인이 드러나는 오류로 알린다."""
    if not model:
        raise LLMUnavailableError(f"{env_name} 가 비어 있습니다 — .env 에 사용할 모델 ID 를 설정하세요.")
    return model


def split_system(messages: list[ChatMessage]) -> tuple[str, list[ChatMessage]]:
    """system 메시지를 하나로 합쳐 분리 (Claude/Gemini 변환에 공통 사용)."""
    system = "\n\n".join(m.content for m in messages if m.role == "system")
    rest = [m for m in messages if m.role != "system"]
    return system, rest


class LLMProvider(ABC):
    name: str

    def __init__(self) -> None:
        self.last_stream_usage = StreamUsage()

    @abstractmethod
    async def chat(self, messages: list[ChatMessage], config: GenerationConfig) -> ChatResult: ...

    @abstractmethod
    def stream_chat(self, messages: list[ChatMessage], config: GenerationConfig) -> AsyncIterator[str]: ...

    @abstractmethod
    async def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]: ...

    async def describe_image(
        self, image: bytes, mime: str, instruction: str, config: GenerationConfig
    ) -> ChatResult:
        """이미지 1장 + 지시문 → 텍스트. 비전을 지원하는 제공자만 구현한다."""
        raise LLMNotSupportedError(f"{self.name} does not support images")

    async def health_check(self) -> bool:
        return True
