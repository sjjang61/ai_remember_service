"""지난 대화 목록 — 요약 제목·메시지 수·정렬 (CLAUDE.md 9.4, 12). 대화는 모두 합성 데이터."""

from __future__ import annotations

from typing import Any

from app.db.models import ChatSession
from app.llm.base import ChatMessage, GenerationConfig
from app.services.chat.titles import clean_title, generate_title
from tests.conftest import Env, create_space, persona_responder, signup


def _title_responder(messages: list[ChatMessage], config: GenerationConfig) -> str:
    system = messages[0].content if messages and messages[0].role == "system" else ""
    if "짧은 제목" in system:
        return '{"title": "첫 출근 이야기"}'
    return persona_responder(messages, config)


async def _start(env: Env, h: dict[str, str], sid: int, **body: Any) -> int:
    r = await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={"mode": "free", **body}, headers=h)
    assert r.status_code == 201, r.text
    return int(r.json()["id"])


async def _say(env: Env, h: dict[str, str], session_id: int, text: str) -> None:
    r = await env.client.post(
        f"/api/v1/chat/sessions/{session_id}/messages", json={"content": text}, headers=h
    )
    assert r.status_code == 200, r.text


async def _list(env: Env, h: dict[str, str], sid: int) -> list[dict[str, Any]]:
    r = await env.client.get(f"/api/v1/spaces/{sid}/chat/sessions", headers=h)
    assert r.status_code == 200
    return list(r.json())


def _title_calls(env: Env) -> int:
    return sum(1 for c in env.fake.calls if "짧은 제목" in c[0].content)


async def test_title_after_first_exchange_and_listing(env: Env) -> None:
    env.fake.responder = _title_responder
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    empty = await _start(env, h, sid)  # 메시지 없는 빈 대화
    s1 = await _start(env, h, sid)
    await _say(env, h, s1, "엄마 나 오늘 첫 출근했어")
    assert await env.tasks.drain() == ["title_chat_session"]

    items = await _list(env, h, sid)
    first = items[0]
    assert first["id"] == s1 and first["title"] == "첫 출근 이야기" and first["turn_count"] == 2
    assert first["last_activity_at"].endswith("Z")
    assert next(i for i in items if i["id"] == empty)["turn_count"] == 0

    # 멱등: 새 대화가 없으면 다시 만들지 않는다
    calls = _title_calls(env)
    env.tasks.push("title_chat_session", {"session_id": s1})
    await env.tasks.drain()
    assert _title_calls(env) == calls

    # 2~3번째 메시지에서는 다시 만들지 않고, 4번째에서 다듬는다
    for msg in ("회사 사람들이 친절해", "점심은 김치찌개 먹었어"):
        await _say(env, h, s1, msg)
    assert env.tasks.pending == []
    await _say(env, h, s1, "내일도 힘내볼게")
    assert await env.tasks.drain() == ["title_chat_session"]
    assert _title_calls(env) == calls + 1

    # 대화를 마치면 전체를 반영해 한 번 더
    r = await env.client.post(f"/api/v1/chat/sessions/{s1}/end", headers=h)
    assert r.status_code in (200, 204)
    assert "title_chat_session" in await env.tasks.drain()


async def test_titles_are_private_to_the_owner_of_the_chat(env: Env) -> None:
    env.fake.responder = _title_responder
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    s1 = await _start(env, h, sid)
    await _say(env, h, s1, "엄마 나 오늘 첫 출근했어")
    await env.tasks.drain()
    h2 = await signup(env.client, email="other@example.com", nickname="남")
    r = await env.client.get(f"/api/v1/spaces/{sid}/chat/sessions", headers=h2)
    assert r.status_code in (403, 404)


async def test_crisis_turns_are_not_used_for_titles(env: Env) -> None:
    env.fake.responder = _title_responder
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    s1 = await _start(env, h, sid)
    await _say(env, h, s1, "요즘 너무 외로워")  # low: 대화는 이어지지만 제목 재료에서는 뺀다
    await env.tasks.drain()
    assert _title_calls(env) == 0
    async with env.sessionmaker() as db:
        assert (await db.get(ChatSession, s1)).title is None  # type: ignore[union-attr]
        assert await generate_title(db, env.llm, s1) is None


async def test_default_titles_for_farewell_and_recall(env: Env) -> None:
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    s = await _start(env, h, sid, mode="farewell")
    assert next(i for i in await _list(env, h, sid) if i["id"] == s)["title"] == "작별 인사"


async def test_untitled_past_chats_get_titles_when_listed(env: Env) -> None:
    env.fake.responder = _title_responder
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    s1 = await _start(env, h, sid)
    await _say(env, h, s1, "엄마 나 오늘 첫 출근했어")
    env.tasks.pending.clear()  # 제목 기능 도입 전 대화처럼 제목 없이 남긴다
    await _list(env, h, sid)
    assert await env.tasks.drain() == ["title_chat_session"]
    assert (await _list(env, h, sid))[0]["title"] == "첫 출근 이야기"
    assert env.tasks.pending == []  # 제목을 만든 뒤에는 다시 맡기지 않는다


def test_clean_title_rules() -> None:
    assert clean_title('{"title": "“제주 바다 추억”"}') == "제주 바다 추억"
    assert clean_title('{"title": ""}') is None
    assert clean_title("엄마한테 010-1234-5678 알려준 날") == "엄마한테 [전화번호] 알려준 날"
    assert clean_title('{"title": "죽고 싶다고 말한 날"}') is None  # 위기 표현은 목록에 노출하지 않는다
    assert len(clean_title("가" * 80) or "") == 30
