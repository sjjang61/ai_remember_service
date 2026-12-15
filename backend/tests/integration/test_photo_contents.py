"""사진 내용 분석과 대화의 사진 참조 (CLAUDE.md 8.3-4, 9.1-[7]). 사진·대화는 모두 합성 데이터."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.db.models import Photo
from app.vector.store import PHOTO_CAPTIONS, PHOTO_CONTENTS
from app.vision.encoder import set_image_encoder
from tests.conftest import Env, parse_sse, signup
from tests.integration.test_api_flow import _setup_space_with_chat, _upload_trip_photos
from tests.photo_utils import FakeImageEncoder

BLUE = {"IMG_1.jpg", "IMG_2.jpg"}  # 제주 바다 사진 (파랑)


async def _session(env: Env, h: dict[str, str], sid: int, **body: Any) -> dict[str, Any]:
    r = await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={"mode": "free", **body}, headers=h)
    assert r.status_code == 201, r.text
    return dict(r.json())


async def _refs(env: Env, h: dict[str, str], session_id: int, content: str) -> dict[str, Any]:
    r = await env.client.post(
        f"/api/v1/chat/sessions/{session_id}/messages", json={"content": content}, headers=h
    )
    assert r.status_code == 200, r.text
    events = parse_sse(r.text)
    kinds = [e for e, _ in events]
    assert kinds[-1] == "done"
    return next((d for e, d in events if e == "refs"), {"event_ids": [], "photos": []})


async def _filenames(env: Env, photo_ids: list[int]) -> set[str]:
    async with env.sessionmaker() as db:
        rows = (await db.execute(select(Photo.original_filename).where(Photo.id.in_(photo_ids)))).scalars()
        return {str(r) for r in rows}


async def _setup(env: Env) -> tuple[dict[str, str], int, FakeImageEncoder]:
    enc = FakeImageEncoder()
    set_image_encoder(enc)
    h, sid = await _setup_space_with_chat(env)
    await _upload_trip_photos(env, h, sid)  # index_photo_contents 까지 실행됨
    return h, sid, enc


async def test_photos_are_indexed_locally_and_idempotently(env: Env) -> None:
    h, sid, enc = await _setup(env)
    points = env.vectors.data[PHOTO_CONTENTS]
    assert len(points) == 7 and enc.image_calls == 7
    assert all(p.payload["space_id"] == sid and "base" in p.payload for p in points.values())
    assert env.fake.image_calls == []  # 동의 전에는 외부 비전 LLM으로 아무것도 보내지 않는다

    env.tasks.push("index_photo_contents", {"space_id": sid})
    await env.tasks.drain()
    assert enc.image_calls == 7 and len(env.vectors.data[PHOTO_CONTENTS]) == 7  # 재실행해도 중복 없음


async def test_unrelated_message_gets_no_photo(env: Env) -> None:
    h, sid, _ = await _setup(env)
    s = await _session(env, h, sid)
    for msg in ("엄마 뭐해?", "오늘 회사 다녀왔어", "나 밥 먹었어"):
        refs = await _refs(env, h, s["id"], msg)
        assert refs["photos"] == [], msg


async def test_related_message_attaches_matching_photo(env: Env) -> None:
    h, sid, _ = await _setup(env)
    s = await _session(env, h, sid)
    refs = await _refs(env, h, s["id"], "그때 바다 보러 갔던 거 기억나?")
    assert len(refs["photos"]) == 1
    photo = refs["photos"][0]
    assert await _filenames(env, [photo["photo_id"]]) <= BLUE
    assert photo["event_id"] in refs["event_ids"]
    # 사진의 추억이 프롬프트에도 들어간다 (답장이 사진과 맞물리도록)
    assert "2021년 05월 01일" in env.fake.calls[-1][0].content

    hist = (await env.client.get(f"/api/v1/chat/sessions/{s['id']}/messages", headers=h)).json()
    assert hist[-1]["ref_photos"] == [photo]


async def test_without_encoder_falls_back_to_checked_event_cover(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)  # 인코더 없음 (conftest 기본)
    await _upload_trip_photos(env, h, sid)
    assert PHOTO_CONTENTS not in env.vectors.data or not env.vectors.data[PHOTO_CONTENTS]
    s = await _session(env, h, sid)
    # 테스트 환경엔 역지오코딩이 없어 장소명 대신 이벤트 제목("바닷가 산책")으로 짚는다 → 답장 후 관련도 검사 통과
    refs = await _refs(env, h, s["id"], "바닷가 산책 갔던 날 기억나?")
    assert refs["photos"] and refs["photos"][0]["event_id"] in refs["event_ids"]
    refs = await _refs(env, h, s["id"], "엄마 뭐해?")
    assert refs["photos"] == []


async def test_caption_opt_in_is_owner_only_and_clears_on_opt_out(env: Env) -> None:
    h, sid, _ = await _setup(env)
    env.fake.caption_for = lambda b: "파란 바다가 보이는 해변. 표지판 010-1234-5678"

    # 함께 관리하는 가족은 외부 분석 동의를 바꿀 수 없다
    h2 = await signup(env.client, email="editor@example.com", nickname="동생")
    r = await env.client.post(
        f"/api/v1/spaces/{sid}/members", json={"email": "editor@example.com", "role": "editor"}, headers=h
    )
    assert r.status_code in (200, 201), r.text
    r = await env.client.patch(f"/api/v1/spaces/{sid}", json={"photo_caption_opt_in": True}, headers=h2)
    assert r.status_code == 403

    r = await env.client.patch(f"/api/v1/spaces/{sid}", json={"photo_caption_opt_in": True}, headers=h)
    assert r.status_code == 200 and r.json()["photo_caption_opt_in"] is True
    assert await env.tasks.drain() == ["index_photo_contents"]
    assert len(env.fake.image_calls) == 7
    async with env.sessionmaker() as db:
        captions = list((await db.execute(select(Photo.caption).where(Photo.space_id == sid))).scalars())
    assert all(c and "바다" in c and "010-1234-5678" not in c for c in captions)  # PII 마스킹
    assert len(env.vectors.data[PHOTO_CAPTIONS]) == 7

    s = await _session(env, h, sid)
    await _refs(env, h, s["id"], "바다 보러 갔던 거 기억나?")
    assert "[사진: 파란 바다가 보이는 해변" in env.fake.calls[-1][0].content

    r = await env.client.patch(f"/api/v1/spaces/{sid}", json={"photo_caption_opt_in": False}, headers=h)
    assert r.status_code == 200
    await env.tasks.drain()
    async with env.sessionmaker() as db:
        captions = list((await db.execute(select(Photo.caption).where(Photo.space_id == sid))).scalars())
    assert captions and all(c is None for c in captions)
    assert not env.vectors.data[PHOTO_CAPTIONS]
    assert len(env.fake.image_calls) == 7  # 끈 뒤에는 더 보내지 않는다


async def test_recall_opening_shows_event_photo(env: Env) -> None:
    h, sid, _ = await _setup(env)
    events = (await env.client.get(f"/api/v1/spaces/{sid}/memories", headers=h)).json()
    items = events["items"] if isinstance(events, dict) else events
    ev = next(e for e in items if e.get("cover_photo_id") or e.get("cover_thumb_url"))
    s = await _session(env, h, sid, mode="recall", event_id=ev["id"])
    opening = s["opening_turn"]
    assert opening and opening["ref_photos"] and opening["ref_photos"][0]["event_id"] == ev["id"]


async def test_purge_removes_photo_vectors(env: Env) -> None:
    h, sid, _ = await _setup(env)
    r = await env.client.delete(f"/api/v1/spaces/{sid}", headers=h)
    assert r.status_code == 202
    await env.tasks.drain()
    assert not [p for p in env.vectors.data[PHOTO_CONTENTS].values() if p.payload["space_id"] == sid]
