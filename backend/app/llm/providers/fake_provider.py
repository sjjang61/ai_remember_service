"""테스트·로컬 개발용 결정적(deterministic) 제공자. API 키 없이도 전체 플로우를 돌려볼 수 있다."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import AsyncIterator, Callable

from app.llm.base import ChatMessage, ChatResult, GenerationConfig, LLMProvider, LLMUnavailableError

Responder = Callable[[list[ChatMessage], GenerationConfig], str]


def _default_responder(messages: list[ChatMessage], config: GenerationConfig) -> str:
    if config.response_format == "json":
        return json.dumps(
            {"title": "함께한 하루", "summary": "기록을 바탕으로 정리한 추억이에요."}, ensure_ascii=False
        )
    return "응 그래 ㅎㅎ 오늘도 밥 잘 챙겨 먹어"


class FakeLLMProvider(LLMProvider):
    def __init__(
        self,
        name: str = "fake",
        responder: Responder | None = None,
        dim: int = 16,
        fail: bool = False,
    ) -> None:
        super().__init__()
        self.name = name
        self.responder = responder or _default_responder
        self.dim = dim
        self.fail = fail
        self.calls: list[list[ChatMessage]] = []
        self.image_calls: list[int] = []
        self.caption_for: Callable[[bytes], str] | None = None

    async def chat(self, messages: list[ChatMessage], config: GenerationConfig) -> ChatResult:
        if self.fail:
            raise LLMUnavailableError(f"{self.name} down")
        self.calls.append(messages)
        text = self.responder(messages, config)
        return ChatResult(
            text, config.model or "fake-model", self.name, len(str(messages)) // 4, len(text) // 4
        )

    async def stream_chat(self, messages: list[ChatMessage], config: GenerationConfig) -> AsyncIterator[str]:
        if self.fail:
            raise LLMUnavailableError(f"{self.name} down")
        self.calls.append(messages)
        text = self.responder(messages, config)
        for i in range(0, len(text), 3):
            yield text[i : i + 3]
        self.last_stream_usage.model = config.model or "fake-model"
        self.last_stream_usage.input_tokens = len(str(messages)) // 4
        self.last_stream_usage.output_tokens = len(text) // 4

    async def describe_image(
        self, image: bytes, mime: str, instruction: str, config: GenerationConfig
    ) -> ChatResult:
        if self.fail:
            raise LLMUnavailableError(f"{self.name} down")
        self.image_calls.append(len(image))
        text = self.caption_for(image) if self.caption_for else "사진 속 풍경"
        return ChatResult(text, config.model or "fake-model", self.name, 85, len(text) // 4)

    async def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        """문자 n-gram 해시 기반 임베딩 — 비슷한 문장이 비슷한 벡터가 되도록."""
        out: list[list[float]] = []
        for t in texts:
            v = [0.0] * self.dim
            for i in range(max(1, len(t) - 1)):
                h = int(hashlib.md5(t[i : i + 2].encode()).hexdigest(), 16)
                v[h % self.dim] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v])
        return out
