"""테스트 공용 fixture. 외부 의존(MySQL/Qdrant/S3/LLM)은 모두 인메모리 대체물로 교체한다.
모든 대화/사진 데이터는 합성(가상) 데이터다 (CLAUDE.md 15.1).
"""

from __future__ import annotations

import os

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-unit-tests-only-32b")
os.environ["LLM_TASK_ROUTING"] = "{}"
os.environ["LLM_DEFAULT_PROVIDER"] = "fake"
os.environ["LLM_FALLBACK_ORDER"] = "fake"
for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "KAKAO_REST_API_KEY"):
    os.environ[k] = ""

from collections.abc import AsyncIterator, Callable, Iterator  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.core.config import Settings, get_settings  # noqa: E402
from app.db import models  # noqa: E402, F401
from app.db.base import Base  # noqa: E402
from app.db.session import get_db, set_engine  # noqa: E402
from app.llm.base import ChatMessage, GenerationConfig  # noqa: E402
from app.llm.providers.fake_provider import FakeLLMProvider  # noqa: E402
from app.llm.registry import LLMRegistry, get_llm_registry  # noqa: E402
from app.main import create_app  # noqa: E402
from app.storage.s3 import InMemoryStorage, get_storage  # noqa: E402
from app.vector.store import InMemoryVectorStore, get_vector_store  # noqa: E402
from app.vision.encoder import set_image_encoder  # noqa: E402
from app.workers import dispatch  # noqa: E402
from app.workers.pipeline import WorkerDeps, run_task  # noqa: E402

# 개발자 로컬 .env 가 테스트 설정에 섞이지 않도록 (.env 의 dict 값은 생성자 인자와 병합된다)
Settings.model_config["env_file"] = None

FIXTURES = Path(__file__).parent / "fixtures"
get_settings.cache_clear()


def persona_responder(messages: list[ChatMessage], config: GenerationConfig) -> str:
    """Fake LLM: 작업 종류에 따라 결정적 응답."""
    system = messages[0].content if messages and messages[0].role == "system" else ""
    last = messages[-1].content if messages else ""
    if "안전 분류기" in system:
        return '{"level": "none", "score": 0.0}'
    if config.response_format == "json" and "말투와 성격을 분석" in system:
        return (
            '{"personality": "다정하고 걱정이 많음", "speech_style": "반말, 짧게 끊어 보냄", '
            '"how_calls_user": ["우리 딸"], "catchphrases": ["밥은 먹었니"], "emoji": ["😊"]}'
        )
    if config.response_format == "json":
        return '{"title": "바닷가 산책", "summary": "함께 바닷가를 걸었던 날"}'
    if "카드를 열었습니다" in last:
        return "그날 바다 기억나? ㅎㅎ"
    return "우리 딸 밥은 먹었어? ㅎㅎ 오늘도 힘내"


@dataclass
class TaskQueue:
    deps: WorkerDeps | None = None
    pending: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def push(self, name: str, kwargs: dict[str, Any]) -> None:
        self.pending.append((name, kwargs))

    async def drain(self) -> list[str]:
        ran: list[str] = []
        assert self.deps is not None
        while self.pending:
            name, kwargs = self.pending.pop(0)
            await run_task(name, self.deps, kwargs)
            ran.append(name)
        return ran


@dataclass
class Env:
    client: httpx.AsyncClient
    sessionmaker: async_sessionmaker[AsyncSession]
    storage: InMemoryStorage
    vectors: InMemoryVectorStore
    llm: LLMRegistry
    fake: FakeLLMProvider
    tasks: TaskQueue


@pytest.fixture(autouse=True)
def _no_photo_encoder() -> Iterator[None]:
    """테스트에서 실제 CLIP 모델을 내려받지 않도록 기본은 사진 내용 분석 끔 (필요한 테스트가 직접 넣는다)."""
    set_image_encoder(None)
    yield
    set_image_encoder(None)


@pytest.fixture
async def env() -> AsyncIterator[Env]:
    engine = create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    set_engine(engine)
    sm = async_sessionmaker(engine, expire_on_commit=False)

    fake = FakeLLMProvider(name="fake", responder=persona_responder, dim=64)
    llm = LLMRegistry(get_settings(), providers={"fake": fake})
    storage = InMemoryStorage()
    vectors = InMemoryVectorStore()
    tasks = TaskQueue()
    tasks.deps = WorkerDeps(sm, llm, storage, vectors, None, lambda name, **kw: tasks.push(name, kw))
    dispatch.set_dispatcher(tasks.push)

    app = create_app(with_lifespan=False)

    async def _db() -> AsyncIterator[AsyncSession]:
        async with sm() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_llm_registry] = lambda: llm
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_vector_store] = lambda: vectors

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        yield Env(client, sm, storage, vectors, llm, fake, tasks)
    dispatch.reset_dispatcher()
    await engine.dispose()


async def signup(
    client: httpx.AsyncClient, email: str = "user@example.com", nickname: str = "지은"
) -> dict[str, str]:
    r = await client.post(
        "/api/v1/auth/signup", json={"email": email, "password": "password123", "nickname": nickname}
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


CONSENT = {
    "own_records_only": True,
    "relation_confirmed": True,
    "no_known_refusal": True,
    "understands_ai": True,
}


async def create_space(client: httpx.AsyncClient, headers: dict[str, str], **extra: Any) -> dict[str, Any]:
    body = {
        "deceased_name": "김영희",
        "deceased_nickname": "엄마",
        "relation": "어머니",
        "how_deceased_called_user": "우리 딸",
        "consent": CONSENT,
        **extra,
    }
    r = await client.post("/api/v1/spaces", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return dict(r.json())


async def upload_file(
    env: Env, headers: dict[str, str], space_id: int, kind: str, filename: str, data: bytes
) -> int:
    r = await env.client.post(
        f"/api/v1/spaces/{space_id}/uploads/presign",
        json={"kind": kind, "filename": filename, "size_bytes": len(data)},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    upload_id = int(r.json()["upload_id"])
    key = r.json()["upload_url"].removeprefix("memory://put/")
    await env.storage.put(key, data, "application/octet-stream")  # 클라이언트의 presigned PUT 대체
    r = await env.client.post(f"/api/v1/spaces/{space_id}/uploads/{upload_id}/complete", headers=headers)
    assert r.status_code == 200, r.text
    return upload_id


def parse_sse(text: str) -> list[tuple[str, dict[str, Any]]]:
    import json

    out = []
    for block in text.strip().split("\n\n"):
        ev, data = "", ""
        for line in block.splitlines():
            if line.startswith("event: "):
                ev = line[7:]
            elif line.startswith("data: "):
                data += line[6:]
        if ev:
            out.append((ev, json.loads(data)))
    return out


Factory = Callable[..., Any]
