"""LLM 레지스트리 & Task 라우팅 & Fallback (CLAUDE.md 7.4).

우선순위: 메모리 공간 설정 > 전역 Task 라우팅 설정(DB > env) > 기본 제공자
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from typing import Any

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.llm.base import (
    ChatMessage,
    ChatResult,
    GenerationConfig,
    LLMNotSupportedError,
    LLMProvider,
    LLMTask,
    LLMTimeoutError,
    LLMUnavailableError,
)

log = get_logger(__name__)

# Task별 기본 생성 파라미터
TASK_DEFAULTS: dict[LLMTask, GenerationConfig] = {
    LLMTask.PERSONA_CHAT: GenerationConfig(temperature=0.8, max_tokens=400),
    LLMTask.STYLE_ANALYSIS: GenerationConfig(temperature=0.2, max_tokens=2000, response_format="json"),
    LLMTask.MEMORY_SUMMARY: GenerationConfig(temperature=0.5, max_tokens=300, response_format="json"),
    LLMTask.SAFETY_CHECK: GenerationConfig(temperature=0.0, max_tokens=100, response_format="json"),
    LLMTask.EMBEDDING: GenerationConfig(),
    LLMTask.IMAGE_CAPTION: GenerationConfig(temperature=0.2, max_tokens=200),
}

_FALLBACK_ERRORS = (LLMUnavailableError, LLMTimeoutError)


@dataclass(frozen=True)
class RouteOverride:
    provider: str
    model: str | None = None
    params: dict[str, Any] | None = None


class LLMRegistry:
    def __init__(
        self, settings: Settings | None = None, providers: dict[str, LLMProvider] | None = None
    ) -> None:
        self.settings = settings or get_settings()
        self._providers: dict[str, LLMProvider] = providers if providers is not None else {}
        # DB(llm_settings)에서 로드된 오버라이드: (scope, scope_id, task) -> RouteOverride
        self._overrides: dict[tuple[str, int, str], RouteOverride] = {}
        if providers is None:
            self._build_from_settings()

    def _build_from_settings(self) -> None:
        s = self.settings
        if s.anthropic_api_key:
            from app.llm.providers.claude_provider import ClaudeProvider

            self.register(ClaudeProvider(s.anthropic_api_key, s.claude_chat_model))
        if s.openai_api_key:
            from app.llm.providers.openai_provider import OpenAIProvider

            self.register(OpenAIProvider(s.openai_api_key, s.openai_chat_model, s.openai_embed_model))
        if s.gemini_api_key:
            from app.llm.providers.gemini_provider import GeminiProvider

            self.register(GeminiProvider(s.gemini_api_key, s.gemini_chat_model, s.gemini_embed_model))
        missing = [
            env
            for key, model, env in (
                (s.anthropic_api_key, s.claude_chat_model, "CLAUDE_CHAT_MODEL"),
                (s.openai_api_key, s.openai_chat_model, "OPENAI_CHAT_MODEL"),
                (s.openai_api_key, s.openai_embed_model, "OPENAI_EMBED_MODEL"),
                (s.gemini_api_key, s.gemini_chat_model, "GEMINI_CHAT_MODEL"),
                (s.gemini_api_key, s.gemini_embed_model, "GEMINI_EMBED_MODEL"),
            )
            if key and not model
        ]
        if missing:  # 키는 있는데 모델 ID 가 비어 있으면 해당 용도 호출이 모두 실패한다
            log.warning("llm.model_not_configured", env=missing)
        if not self._providers and s.is_local:
            # 키가 하나도 없으면 로컬에선 Fake로 동작 (운영에서는 에러)
            from app.llm.providers.fake_provider import FakeLLMProvider

            log.warning("llm.no_api_keys_using_fake")
            self.register(FakeLLMProvider(name="fake", dim=s.embedding_dim))

    def register(self, provider: LLMProvider) -> None:
        self._providers[provider.name] = provider

    @property
    def available(self) -> list[str]:
        return list(self._providers)

    def get(self, provider: str) -> LLMProvider:
        if provider not in self._providers:
            raise LLMUnavailableError(f"provider '{provider}' is not configured")
        return self._providers[provider]

    def set_override(self, scope: str, scope_id: int, task: str, override: RouteOverride | None) -> None:
        key = (scope, scope_id, task)
        if override is None:
            self._overrides.pop(key, None)
        else:
            self._overrides[key] = override

    def _resolve_name(self, task: LLMTask, space_id: int | None, space_provider: str | None) -> RouteOverride:
        if space_id is not None:
            ov = self._overrides.get(("space", space_id, task.value))
            if ov:
                return ov
        if space_provider and task != LLMTask.EMBEDDING:
            # 임베딩은 공간별로 바꾸면 벡터 공간이 섞이므로 전역 설정만 따른다
            return RouteOverride(space_provider)
        ov = self._overrides.get(("global", 0, task.value))
        if ov:
            return ov
        name = self.settings.llm_task_routing.get(task.value) or self.settings.llm_default_provider
        return RouteOverride(name)

    def _first_available(self, preferred: str, task: LLMTask) -> str:
        chain = [preferred, *self.settings.llm_fallback_order, *self._providers]
        for name in chain:
            if name in self._providers and not (task == LLMTask.EMBEDDING and name == "claude"):
                return name
        raise LLMUnavailableError(f"no provider available for {task}")

    def for_task(
        self, task: LLMTask, space_id: int | None = None, space_provider: str | None = None
    ) -> tuple[LLMProvider, GenerationConfig]:
        route = self._resolve_name(task, space_id, space_provider)
        name = self._first_available(route.provider, task)
        config = TASK_DEFAULTS[task]
        if route.model and name == route.provider:
            config = replace(config, model=route.model)
        if route.params:
            allowed = {k: v for k, v in route.params.items() if k in {"temperature", "max_tokens", "top_p"}}
            config = replace(config, **allowed)
        return self._providers[name], config

    def _fallback_chain(self, first: LLMProvider, task: LLMTask) -> list[LLMProvider]:
        names = [first.name] + [n for n in self.settings.llm_fallback_order if n != first.name]
        names += [n for n in self._providers if n not in names]
        return [
            self._providers[n]
            for n in names
            if n in self._providers and not (task == LLMTask.EMBEDDING and n == "claude")
        ]

    async def chat(
        self,
        task: LLMTask,
        messages: list[ChatMessage],
        space_id: int | None = None,
        space_provider: str | None = None,
        config: GenerationConfig | None = None,
    ) -> ChatResult:
        provider, default_cfg = self.for_task(task, space_id, space_provider)
        cfg = config or default_cfg
        last_exc: Exception | None = None
        for i, p in enumerate(self._fallback_chain(provider, task)):
            try:
                if i > 0:
                    log.warning("llm.fallback", task=task.value, from_=provider.name, to=p.name)
                    cfg = replace(cfg, model=None)
                return await p.chat(messages, cfg)
            except _FALLBACK_ERRORS as exc:
                last_exc = exc
        raise LLMUnavailableError(str(last_exc))

    async def stream(
        self,
        task: LLMTask,
        messages: list[ChatMessage],
        space_id: int | None = None,
        space_provider: str | None = None,
    ) -> tuple[LLMProvider, AsyncIterator[str]]:
        """첫 토큰 전에 실패한 경우에만 다음 제공자로 넘어간다 (중간에 바꾸면 말투가 섞임)."""
        provider, cfg = self.for_task(task, space_id, space_provider)
        last_exc: Exception | None = None
        for i, p in enumerate(self._fallback_chain(provider, task)):
            c = cfg if i == 0 else replace(cfg, model=None)
            it = p.stream_chat(messages, c).__aiter__()
            try:
                first = await it.__anext__()
            except StopAsyncIteration:
                return p, _empty()
            except _FALLBACK_ERRORS as exc:
                last_exc = exc
                log.warning("llm.fallback", task=task.value, from_=p.name, reason=type(exc).__name__)
                continue
            return p, _prepend(first, it)
        raise LLMUnavailableError(str(last_exc))

    async def describe_image(
        self, image: bytes, mime: str, instruction: str, space_id: int | None = None
    ) -> ChatResult:
        """(Opt-in) 사진 장면 설명. 비전 미지원 제공자는 건너뛴다. 공간의 대화용 제공자 지정은 따르지 않는다."""
        provider, cfg = self.for_task(LLMTask.IMAGE_CAPTION, space_id)
        last_exc: Exception | None = None
        for i, p in enumerate(self._fallback_chain(provider, LLMTask.IMAGE_CAPTION)):
            try:
                return await p.describe_image(
                    image, mime, instruction, cfg if i == 0 else replace(cfg, model=None)
                )
            except (*_FALLBACK_ERRORS, LLMNotSupportedError) as exc:
                last_exc = exc
        raise LLMUnavailableError(str(last_exc))

    async def embed(self, texts: list[str]) -> list[list[float]]:
        provider, _ = self.for_task(LLMTask.EMBEDDING)
        last_exc: Exception | None = None
        for p in self._fallback_chain(provider, LLMTask.EMBEDDING):
            try:
                return await p.embed(texts)
            except (*_FALLBACK_ERRORS, LLMNotSupportedError) as exc:
                last_exc = exc
        raise LLMUnavailableError(str(last_exc))


async def _empty() -> AsyncIterator[str]:
    return
    yield  # pragma: no cover


async def _prepend(first: str, it: AsyncIterator[str]) -> AsyncIterator[str]:
    yield first
    async for x in it:
        yield x


_registry: LLMRegistry | None = None


def get_llm_registry() -> LLMRegistry:
    """FastAPI Depends 용. 테스트에서는 dependency_overrides로 교체."""
    global _registry
    if _registry is None:
        _registry = LLMRegistry()
    return _registry
