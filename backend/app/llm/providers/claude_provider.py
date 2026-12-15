from __future__ import annotations

import base64
from collections.abc import AsyncIterator, Callable
from typing import Any

import anthropic

from app.llm.base import (
    ChatMessage,
    ChatResult,
    GenerationConfig,
    LLMContentFilteredError,
    LLMError,
    LLMNotSupportedError,
    LLMProvider,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
    require_model,
    split_system,
)

_JSON_INSTRUCTION = "\n\n반드시 유효한 JSON 객체 하나만 출력하세요. 코드블록이나 설명을 덧붙이지 마세요."


def to_claude_request(
    messages: list[ChatMessage], config: GenerationConfig, default_model: str
) -> dict[str, Any]:
    """system 메시지를 별도 `system` 파라미터로 분리하고, 연속된 같은 role은 병합한다."""
    system, rest = split_system(messages)
    if config.response_format == "json":
        system += _JSON_INSTRUCTION
    merged: list[dict[str, str]] = []
    for m in rest:
        if merged and merged[-1]["role"] == m.role:
            merged[-1]["content"] += "\n" + m.content
        else:
            merged.append({"role": m.role, "content": m.content})
    params: dict[str, Any] = {
        "model": require_model(config.model or default_model, "CLAUDE_CHAT_MODEL"),
        "max_tokens": config.max_tokens,
        "messages": merged,
        "temperature": config.temperature,
    }
    if system:
        params["system"] = system
    if config.top_p is not None:
        params["top_p"] = config.top_p
    if config.stop:
        params["stop_sequences"] = config.stop
    return params


def _map_error(exc: Exception) -> LLMError:
    if isinstance(exc, LLMError):
        return exc
    if isinstance(exc, anthropic.RateLimitError):
        return LLMRateLimitError(str(exc))
    if isinstance(exc, anthropic.APITimeoutError):
        return LLMTimeoutError(str(exc))
    if isinstance(exc, anthropic.APIStatusError | anthropic.APIConnectionError):
        return LLMUnavailableError(str(exc))
    return LLMError(str(exc))


class ClaudeProvider(LLMProvider):
    name = "claude"

    def __init__(
        self, api_key: str, chat_model: str, client_factory: Callable[[], Any] | None = None
    ) -> None:
        super().__init__()
        self.chat_model = chat_model
        self._client = (
            client_factory() if client_factory else anthropic.AsyncAnthropic(api_key=api_key, timeout=60)
        )

    async def chat(self, messages: list[ChatMessage], config: GenerationConfig) -> ChatResult:
        try:
            resp = await self._client.messages.create(**to_claude_request(messages, config, self.chat_model))
        except Exception as exc:
            raise _map_error(exc) from exc
        if resp.stop_reason == "refusal":
            raise LLMContentFilteredError("refused")
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        return ChatResult(
            content=text,
            model=resp.model,
            provider=self.name,
            input_tokens=resp.usage.input_tokens,
            output_tokens=resp.usage.output_tokens,
            finish_reason=resp.stop_reason,
        )

    async def stream_chat(self, messages: list[ChatMessage], config: GenerationConfig) -> AsyncIterator[str]:
        try:
            async with self._client.messages.stream(
                **to_claude_request(messages, config, self.chat_model)
            ) as stream:
                async for text in stream.text_stream:
                    yield text
                final = await stream.get_final_message()
                self.last_stream_usage.model = final.model
                self.last_stream_usage.input_tokens = final.usage.input_tokens
                self.last_stream_usage.output_tokens = final.usage.output_tokens
        except LLMError:
            raise
        except Exception as exc:
            raise _map_error(exc) from exc

    async def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        # Claude는 임베딩 미지원 → 레지스트리가 EMBEDDING task를 다른 제공자로 위임
        raise LLMNotSupportedError("Claude does not provide embeddings")

    async def describe_image(
        self, image: bytes, mime: str, instruction: str, config: GenerationConfig
    ) -> ChatResult:
        params = to_claude_request([ChatMessage("user", instruction)], config, self.chat_model)
        params["messages"] = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": mime,
                            "data": base64.b64encode(image).decode(),
                        },
                    },
                    {"type": "text", "text": instruction},
                ],
            }
        ]
        try:
            resp = await self._client.messages.create(**params)
        except Exception as exc:
            raise _map_error(exc) from exc
        if resp.stop_reason == "refusal":
            raise LLMContentFilteredError("refused")
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        return ChatResult(
            content=text,
            model=resp.model,
            provider=self.name,
            input_tokens=resp.usage.input_tokens,
            output_tokens=resp.usage.output_tokens,
            finish_reason=resp.stop_reason,
        )
