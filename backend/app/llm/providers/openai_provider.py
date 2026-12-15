from __future__ import annotations

import base64
from collections.abc import AsyncIterator, Callable
from typing import Any

import openai

from app.llm.base import (
    ChatMessage,
    ChatResult,
    GenerationConfig,
    LLMContentFilteredError,
    LLMError,
    LLMProvider,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMUnavailableError,
    require_model,
)


def to_openai_messages(messages: list[ChatMessage]) -> list[dict[str, str]]:
    """OpenAI는 system 메시지를 그대로 사용."""
    return [{"role": m.role, "content": m.content} for m in messages]


def _map_error(exc: Exception) -> LLMError:
    if isinstance(exc, LLMError):
        return exc
    if isinstance(exc, openai.RateLimitError):
        return LLMRateLimitError(str(exc))
    if isinstance(exc, openai.APITimeoutError):
        return LLMTimeoutError(str(exc))
    if isinstance(exc, openai.BadRequestError) and "content" in str(exc).lower():
        return LLMContentFilteredError(str(exc))
    if isinstance(exc, openai.APIStatusError | openai.APIConnectionError):
        return LLMUnavailableError(str(exc))
    return LLMError(str(exc))


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(
        self,
        api_key: str,
        chat_model: str,
        embed_model: str,
        client_factory: Callable[[], Any] | None = None,
    ) -> None:
        super().__init__()
        self.chat_model = chat_model
        self.embed_model = embed_model
        self._client = client_factory() if client_factory else openai.AsyncOpenAI(api_key=api_key, timeout=60)

    def _params(self, messages: list[ChatMessage], config: GenerationConfig) -> dict[str, Any]:
        params: dict[str, Any] = {
            "model": require_model(config.model or self.chat_model, "OPENAI_CHAT_MODEL"),
            "messages": to_openai_messages(messages),
            "temperature": config.temperature,
            "max_completion_tokens": config.max_tokens,
            # 응답 저장 비활성 (CLAUDE.md 2.7 zero-retention / no-training)
            "store": False,
        }
        if config.top_p is not None:
            params["top_p"] = config.top_p
        if config.stop:
            params["stop"] = config.stop
        if config.response_format == "json":
            params["response_format"] = {"type": "json_object"}
        return params

    async def chat(self, messages: list[ChatMessage], config: GenerationConfig) -> ChatResult:
        try:
            resp = await self._client.chat.completions.create(**self._params(messages, config))
        except Exception as exc:
            raise _map_error(exc) from exc
        choice = resp.choices[0]
        if choice.finish_reason == "content_filter":
            raise LLMContentFilteredError("content filtered")
        return ChatResult(
            content=choice.message.content or "",
            model=resp.model,
            provider=self.name,
            input_tokens=resp.usage.prompt_tokens if resp.usage else 0,
            output_tokens=resp.usage.completion_tokens if resp.usage else 0,
            finish_reason=choice.finish_reason,
        )

    async def stream_chat(self, messages: list[ChatMessage], config: GenerationConfig) -> AsyncIterator[str]:
        params = self._params(messages, config) | {"stream": True, "stream_options": {"include_usage": True}}
        try:
            stream = await self._client.chat.completions.create(**params)
            async for chunk in stream:
                if chunk.usage:
                    self.last_stream_usage.model = chunk.model
                    self.last_stream_usage.input_tokens = chunk.usage.prompt_tokens
                    self.last_stream_usage.output_tokens = chunk.usage.completion_tokens
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except LLMError:
            raise
        except Exception as exc:
            raise _map_error(exc) from exc

    async def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        try:
            resp = await self._client.embeddings.create(
                model=require_model(model or self.embed_model, "OPENAI_EMBED_MODEL"), input=texts
            )
        except Exception as exc:
            raise _map_error(exc) from exc
        return [d.embedding for d in resp.data]

    async def describe_image(
        self, image: bytes, mime: str, instruction: str, config: GenerationConfig
    ) -> ChatResult:
        url = f"data:{mime};base64,{base64.b64encode(image).decode()}"
        params = self._params([], config)
        params["messages"] = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": instruction},
                    {"type": "image_url", "image_url": {"url": url, "detail": "low"}},
                ],
            }
        ]
        try:
            resp = await self._client.chat.completions.create(**params)
        except Exception as exc:
            raise _map_error(exc) from exc
        choice = resp.choices[0]
        if choice.finish_reason == "content_filter":
            raise LLMContentFilteredError("content filtered")
        return ChatResult(
            content=choice.message.content or "",
            model=resp.model,
            provider=self.name,
            input_tokens=resp.usage.prompt_tokens if resp.usage else 0,
            output_tokens=resp.usage.completion_tokens if resp.usage else 0,
            finish_reason=choice.finish_reason,
        )
