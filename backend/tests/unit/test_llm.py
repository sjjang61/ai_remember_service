"""LLM Provider 테스트 (CLAUDE.md 15.4): 구현체별 메시지 변환(SDK mock) + 공통 계약 테스트 + 레지스트리 라우팅/폴백."""

from __future__ import annotations

from collections.abc import AsyncIterator
from types import SimpleNamespace as NS
from typing import Any

import pytest

from app.core.config import Settings
from app.llm.base import (
    ChatMessage,
    ChatResult,
    GenerationConfig,
    LLMNotSupportedError,
    LLMProvider,
    LLMTask,
    LLMUnavailableError,
)
from app.llm.providers.claude_provider import ClaudeProvider, to_claude_request
from app.llm.providers.fake_provider import FakeLLMProvider
from app.llm.providers.gemini_provider import GeminiProvider, to_gemini_config, to_gemini_contents
from app.llm.providers.openai_provider import OpenAIProvider
from app.llm.registry import LLMRegistry, RouteOverride

MSGS = [
    ChatMessage("system", "너는 페르소나"),
    ChatMessage("system", "규칙"),
    ChatMessage("user", "안녕"),
    ChatMessage("assistant", "응"),
    ChatMessage("user", "밥 먹었어?"),
    ChatMessage("user", "응?"),
]


# ---- 메시지 변환 ----


def test_claude_request_conversion() -> None:
    req = to_claude_request(MSGS, GenerationConfig(stop=["\n\n"], top_p=0.9, max_tokens=100), "default-model")
    assert req["system"] == "너는 페르소나\n\n규칙"
    assert all(m["role"] != "system" for m in req["messages"])
    # 연속 user 메시지는 병합 (Claude는 role 교대 필요)
    assert req["messages"][-1] == {"role": "user", "content": "밥 먹었어?\n응?"}
    assert req["stop_sequences"] == ["\n\n"]
    assert req["model"] == "default-model" and req["max_tokens"] == 100 and req["top_p"] == 0.9


def test_claude_json_mode_adds_instruction() -> None:
    req = to_claude_request(MSGS, GenerationConfig(response_format="json"), "m")
    assert "JSON" in req["system"]


def test_gemini_conversion() -> None:
    system, contents = to_gemini_contents(MSGS)
    assert system == "너는 페르소나\n\n규칙"
    assert [c["role"] for c in contents] == ["user", "model", "user", "user"]
    cfg = to_gemini_config(system, GenerationConfig(response_format="json", max_tokens=50))
    assert cfg.system_instruction == system
    assert cfg.response_mime_type == "application/json"
    assert cfg.max_output_tokens == 50


# ---- SDK mock 클라이언트 ----


class _OpenAIMock:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}
        self.chat = NS(completions=NS(create=self._create))
        self.embeddings = NS(create=self._embed)

    async def _create(self, **kw: Any) -> Any:
        self.kwargs = kw
        if kw.get("stream"):

            async def gen() -> AsyncIterator[Any]:
                for t in ["안", "녕"]:
                    yield NS(usage=None, choices=[NS(delta=NS(content=t))], model="gpt-x")
                yield NS(usage=NS(prompt_tokens=5, completion_tokens=2), choices=[], model="gpt-x")

            return gen()
        return NS(
            choices=[NS(message=NS(content="안녕"), finish_reason="stop")],
            model="gpt-x",
            usage=NS(prompt_tokens=5, completion_tokens=2),
        )

    async def _embed(self, **kw: Any) -> Any:
        return NS(data=[NS(embedding=[0.1, 0.2]) for _ in kw["input"]])


class _ClaudeStream:
    async def __aenter__(self) -> _ClaudeStream:
        return self

    async def __aexit__(self, *a: Any) -> None:
        return None

    @property
    def text_stream(self) -> AsyncIterator[str]:
        async def gen() -> AsyncIterator[str]:
            for t in ["안", "녕"]:
                yield t

        return gen()

    async def get_final_message(self) -> Any:
        return NS(model="claude-x", usage=NS(input_tokens=5, output_tokens=2))


class _ClaudeMock:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}
        self.messages = NS(create=self._create, stream=self._stream)

    async def _create(self, **kw: Any) -> Any:
        self.kwargs = kw
        return NS(
            content=[NS(type="text", text="안녕")],
            model="claude-x",
            usage=NS(input_tokens=5, output_tokens=2),
            stop_reason="end_turn",
        )

    def _stream(self, **kw: Any) -> _ClaudeStream:
        self.kwargs = kw
        return _ClaudeStream()


class _GeminiMock:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}
        self.aio = NS(
            models=NS(
                generate_content=self._gen,
                generate_content_stream=self._stream,
                embed_content=self._embed,
            )
        )

    async def _gen(self, **kw: Any) -> Any:
        self.kwargs = kw
        return NS(
            text="안녕",
            candidates=[NS(finish_reason="STOP")],
            usage_metadata=NS(prompt_token_count=5, candidates_token_count=2),
        )

    async def _stream(self, **kw: Any) -> AsyncIterator[Any]:
        self.kwargs = kw

        async def gen() -> AsyncIterator[Any]:
            yield NS(text="안", usage_metadata=None)
            yield NS(text="녕", usage_metadata=NS(prompt_token_count=5, candidates_token_count=2))

        return gen()

    async def _embed(self, **kw: Any) -> Any:
        return NS(embeddings=[NS(values=[0.1, 0.2]) for _ in kw["contents"]])


def _providers() -> list[tuple[LLMProvider, Any]]:
    o, c, g = _OpenAIMock(), _ClaudeMock(), _GeminiMock()
    return [
        (OpenAIProvider("k", "gpt-default", "emb", client_factory=lambda: o), o),
        (ClaudeProvider("k", "claude-default", client_factory=lambda: c), c),
        (GeminiProvider("k", "gemini-default", "emb", client_factory=lambda: g), g),
    ]


# ---- 공통 계약 테스트: 모든 구현체가 같은 의미로 동작 ----


@pytest.mark.parametrize("idx", [0, 1, 2], ids=["openai", "claude", "gemini"])
async def test_contract_chat(idx: int) -> None:
    provider, _ = _providers()[idx]
    res = await provider.chat(MSGS, GenerationConfig())
    assert isinstance(res, ChatResult)
    assert res.content == "안녕" and res.provider == provider.name
    assert res.input_tokens == 5 and res.output_tokens == 2


@pytest.mark.parametrize("idx", [0, 1, 2], ids=["openai", "claude", "gemini"])
async def test_contract_stream(idx: int) -> None:
    provider, _ = _providers()[idx]
    text = "".join([t async for t in provider.stream_chat(MSGS, GenerationConfig())])
    assert text == "안녕"
    assert provider.last_stream_usage.input_tokens == 5
    assert provider.last_stream_usage.output_tokens == 2


async def test_openai_passes_system_and_disables_storage() -> None:
    provider, mock = _providers()[0]
    await provider.chat(MSGS, GenerationConfig(response_format="json"))
    assert mock.kwargs["messages"][0] == {"role": "system", "content": "너는 페르소나"}
    assert mock.kwargs["store"] is False
    assert mock.kwargs["response_format"] == {"type": "json_object"}
    assert mock.kwargs["model"] == "gpt-default"


async def test_claude_sdk_receives_system_param() -> None:
    provider, mock = _providers()[1]
    await provider.chat(MSGS, GenerationConfig(model="override"))
    assert mock.kwargs["system"].startswith("너는 페르소나")
    assert mock.kwargs["model"] == "override"


async def test_claude_embedding_not_supported() -> None:
    provider, _ = _providers()[1]
    with pytest.raises(LLMNotSupportedError):
        await provider.embed(["a"])


async def test_embeddings_openai_gemini() -> None:
    for provider, _ in (_providers()[0], _providers()[2]):
        assert await provider.embed(["a", "b"]) == [[0.1, 0.2], [0.1, 0.2]]


async def test_openai_error_mapping() -> None:
    import httpx
    import openai

    class Boom(_OpenAIMock):
        async def _create(self, **kw: Any) -> Any:
            req = httpx.Request("POST", "http://x")
            raise openai.InternalServerError("down", response=httpx.Response(500, request=req), body=None)

    p = OpenAIProvider("k", "m", "e", client_factory=Boom)
    with pytest.raises(LLMUnavailableError):
        await p.chat(MSGS, GenerationConfig())


# ---- 레지스트리 라우팅 & 폴백 (7.4) ----


def _settings(**kw: Any) -> Settings:
    base: dict[str, Any] = {
        "llm_default_provider": "claude",
        "llm_fallback_order": ["claude", "openai", "gemini"],
        "llm_task_routing": {"persona_chat": "claude", "style_analysis": "openai", "embedding": "openai"},
    }
    return Settings(**(base | kw))


def _registry(**fail: bool) -> LLMRegistry:
    providers: dict[str, LLMProvider] = {
        n: FakeLLMProvider(name=n, fail=fail.get(n, False), responder=lambda m, c, n=n: n)  # type: ignore[misc]
        for n in ("claude", "openai", "gemini")
    }
    return LLMRegistry(_settings(), providers=providers)


def test_routing_priority_space_over_global_over_env() -> None:
    reg = _registry()
    assert reg.for_task(LLMTask.STYLE_ANALYSIS)[0].name == "openai"  # env 라우팅
    assert reg.for_task(LLMTask.MEMORY_SUMMARY)[0].name == "claude"  # 기본 제공자
    reg.set_override("global", 0, "style_analysis", RouteOverride("gemini", "g-model"))
    p, cfg = reg.for_task(LLMTask.STYLE_ANALYSIS)
    assert p.name == "gemini" and cfg.model == "g-model"
    assert reg.for_task(LLMTask.PERSONA_CHAT, space_id=7, space_provider="openai")[0].name == "openai"
    reg.set_override("space", 7, "persona_chat", RouteOverride("gemini"))
    assert reg.for_task(LLMTask.PERSONA_CHAT, space_id=7, space_provider="openai")[0].name == "gemini"


def test_embedding_never_routed_to_claude() -> None:
    reg = LLMRegistry(_settings(llm_task_routing={"embedding": "claude"}), providers=_registry()._providers)
    assert reg.for_task(LLMTask.EMBEDDING)[0].name != "claude"
    # 공간 단위 제공자 변경은 임베딩에 적용되지 않음 (벡터 공간 혼합 방지)
    assert reg.for_task(LLMTask.EMBEDDING, space_id=1, space_provider="gemini")[0].name == "openai"


async def test_fallback_on_unavailable() -> None:
    reg = _registry(claude=True)
    res = await reg.chat(LLMTask.PERSONA_CHAT, [ChatMessage("user", "hi")])
    assert res.provider == "openai"


async def test_stream_fallback_before_first_token() -> None:
    reg = _registry(claude=True, openai=True)
    provider, stream = await reg.stream(LLMTask.PERSONA_CHAT, [ChatMessage("user", "hi")])
    assert provider.name == "gemini"
    assert "".join([t async for t in stream]) == "gemini"


async def test_all_down_raises() -> None:
    reg = _registry(claude=True, openai=True, gemini=True)
    with pytest.raises(LLMUnavailableError):
        await reg.chat(LLMTask.PERSONA_CHAT, [ChatMessage("user", "hi")])


async def test_missing_model_id_fails_with_env_name() -> None:
    """모델 ID 가 비어 있으면 SDK 까지 가지 않고 어떤 환경변수를 채워야 하는지 알려 준다."""
    from app.llm.base import LLMUnavailableError
    from app.llm.providers.openai_provider import OpenAIProvider

    async def no_call(**kw: Any) -> Any:
        raise AssertionError("SDK must not be called")

    client = NS(embeddings=NS(create=no_call), chat=NS(completions=NS(create=no_call)))
    p = OpenAIProvider("k", "", "", client_factory=lambda: client)
    with pytest.raises(LLMUnavailableError, match="OPENAI_EMBED_MODEL"):
        await p.embed(["안녕"])
    with pytest.raises(LLMUnavailableError, match="OPENAI_CHAT_MODEL"):
        await p.chat([ChatMessage("user", "안녕")], GenerationConfig())


# ---- (Opt-in) 사진 장면 설명: 제공자별 이미지 메시지 변환 ----

IMG = b"RIFF0000WEBPVP8 synthetic"


@pytest.mark.parametrize("idx", [0, 1, 2], ids=["openai", "claude", "gemini"])
async def test_contract_describe_image(idx: int) -> None:
    provider, _ = _providers()[idx]
    res = await provider.describe_image(
        IMG, "image/webp", "장면을 설명하세요", GenerationConfig(max_tokens=50)
    )
    assert res.content == "안녕" and res.provider == provider.name


async def test_describe_image_message_formats() -> None:
    import base64

    (o, om), (c, cm), (g, gm) = _providers()
    b64 = base64.b64encode(IMG).decode()
    await o.describe_image(IMG, "image/webp", "설명", GenerationConfig())
    parts = om.kwargs["messages"][0]["content"]
    assert parts[1]["image_url"]["url"] == f"data:image/webp;base64,{b64}"
    assert om.kwargs["store"] is False  # 비전 요청도 응답 저장 비활성

    await c.describe_image(IMG, "image/webp", "설명", GenerationConfig())
    src = cm.kwargs["messages"][0]["content"][0]["source"]
    assert src == {"type": "base64", "media_type": "image/webp", "data": b64}
    assert "system" not in cm.kwargs

    await g.describe_image(IMG, "image/webp", "설명", GenerationConfig())
    content = gm.kwargs["contents"][0]
    assert content.parts[0].inline_data.data == IMG and content.parts[1].text == "설명"


async def test_registry_describe_image_skips_providers_without_vision() -> None:
    class NoVision(FakeLLMProvider):
        async def describe_image(self, *a: Any, **kw: Any) -> ChatResult:
            raise LLMNotSupportedError("no vision")

    s = _settings(llm_default_provider="a", llm_fallback_order=["a", "b"], llm_task_routing={})
    reg = LLMRegistry(s, providers={"a": NoVision(name="a"), "b": FakeLLMProvider(name="b")})
    res = await reg.describe_image(IMG, "image/webp", "설명")
    assert res.provider == "b"
