from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Any, cast

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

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
    split_system,
)


def to_gemini_contents(messages: list[ChatMessage]) -> tuple[str, Any]:
    """system → system_instruction, role assistant → model."""
    system, rest = split_system(messages)
    contents = [
        {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]} for m in rest
    ]
    return system, contents


def to_gemini_config(system: str, config: GenerationConfig) -> types.GenerateContentConfig:
    return types.GenerateContentConfig(
        system_instruction=system or None,
        temperature=config.temperature,
        max_output_tokens=config.max_tokens,
        top_p=config.top_p,
        stop_sequences=config.stop or None,
        response_mime_type="application/json" if config.response_format == "json" else None,
    )


def _map_error(exc: Exception) -> LLMError:
    if isinstance(exc, LLMError):
        return exc
    if isinstance(exc, genai_errors.APIError):
        if exc.code == 429:
            return LLMRateLimitError(str(exc))
        if exc.code in (408, 504):
            return LLMTimeoutError(str(exc))
        if exc.code and exc.code >= 500:
            return LLMUnavailableError(str(exc))
    if isinstance(exc, TimeoutError):
        return LLMTimeoutError(str(exc))
    return LLMError(str(exc))


class GeminiProvider(LLMProvider):
    name = "gemini"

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
        self._client = client_factory() if client_factory else genai.Client(api_key=api_key)

    async def chat(self, messages: list[ChatMessage], config: GenerationConfig) -> ChatResult:
        system, contents = to_gemini_contents(messages)
        try:
            resp = await self._client.aio.models.generate_content(
                model=require_model(config.model or self.chat_model, "GEMINI_CHAT_MODEL"),
                contents=contents,
                config=to_gemini_config(system, config),
            )
        except Exception as exc:
            raise _map_error(exc) from exc
        finish = None
        if resp.candidates:
            finish = str(resp.candidates[0].finish_reason)
            if "SAFETY" in finish:
                raise LLMContentFilteredError("blocked by safety")
        usage = resp.usage_metadata
        return ChatResult(
            content=resp.text or "",
            model=require_model(config.model or self.chat_model, "GEMINI_CHAT_MODEL"),
            provider=self.name,
            input_tokens=(usage.prompt_token_count or 0) if usage else 0,
            output_tokens=(usage.candidates_token_count or 0) if usage else 0,
            finish_reason=finish,
        )

    async def stream_chat(self, messages: list[ChatMessage], config: GenerationConfig) -> AsyncIterator[str]:
        system, contents = to_gemini_contents(messages)
        model = require_model(config.model or self.chat_model, "GEMINI_CHAT_MODEL")
        try:
            stream = await self._client.aio.models.generate_content_stream(
                model=model, contents=contents, config=to_gemini_config(system, config)
            )
            async for chunk in stream:
                if chunk.usage_metadata:
                    self.last_stream_usage.model = model
                    self.last_stream_usage.input_tokens = chunk.usage_metadata.prompt_token_count or 0
                    self.last_stream_usage.output_tokens = chunk.usage_metadata.candidates_token_count or 0
                if chunk.text:
                    yield chunk.text
        except LLMError:
            raise
        except Exception as exc:
            raise _map_error(exc) from exc

    async def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        try:
            resp = await self._client.aio.models.embed_content(
                model=require_model(model or self.embed_model, "GEMINI_EMBED_MODEL"),
                contents=cast(Any, texts),
            )
        except Exception as exc:
            raise _map_error(exc) from exc
        return [list(e.values or []) for e in (resp.embeddings or [])]

    async def describe_image(
        self, image: bytes, mime: str, instruction: str, config: GenerationConfig
    ) -> ChatResult:
        model = require_model(config.model or self.chat_model, "GEMINI_CHAT_MODEL")
        contents = [
            types.Content(
                role="user",
                parts=[types.Part.from_bytes(data=image, mime_type=mime), types.Part(text=instruction)],
            )
        ]
        try:
            resp = await self._client.aio.models.generate_content(
                model=model, contents=contents, config=to_gemini_config("", config)
            )
        except Exception as exc:
            raise _map_error(exc) from exc
        if resp.candidates and "SAFETY" in str(resp.candidates[0].finish_reason):
            raise LLMContentFilteredError("blocked by safety")
        usage = resp.usage_metadata
        return ChatResult(
            content=resp.text or "",
            model=model,
            provider=self.name,
            input_tokens=(usage.prompt_token_count or 0) if usage else 0,
            output_tokens=(usage.candidates_token_count or 0) if usage else 0,
        )
