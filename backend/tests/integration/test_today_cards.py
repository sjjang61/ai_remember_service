"""홈 "오늘의 기억 카드"와 그날 대화 보기."""

from __future__ import annotations

from datetime import date

from app.services.memory.today import today_cards
from tests.conftest import Env, create_space, signup
from tests.integration.test_api_flow import _setup_space_with_chat, _upload_trip_photos

DECEASED_LINES = {
    "우리 딸 제주 바다 가자",
    "신발 젖어도 몰라 ㅋㅋ",
    "우리 딸 고생했네ㅠㅠ",
    "엄마가 맛있는 거 해줄게",
    "밥은 먹었니 ㅎㅎ",
}


async def test_today_cards_mix_photo_and_real_quotes(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    await _upload_trip_photos(env, h, sid)

    r = await env.client.get(f"/api/v1/spaces/{sid}/memories/today", headers=h)
    assert r.status_code == 200, r.text
    cards = r.json()
    assert 1 <= len(cards) <= 3
    kinds = {c["kind"] for c in cards}
    assert kinds == {"photo", "chat"}  # 두 종류가 모두 있으면 하나씩은 보여 준다
    for c in cards:
        if c["kind"] == "chat":
            # 그분이 실제로 남긴 문장만 인용 (내 메시지·제외한 화자·마스킹된 문장 제외)
            assert c["title"] in DECEASED_LINES and c["thread_id"] and c["event_id"] is None
        else:
            assert c["event_id"] and c["thumb_url"]
        assert c["date"].endswith("Z")
    # 같은 날에는 같은 카드
    assert (await env.client.get(f"/api/v1/spaces/{sid}/memories/today", headers=h)).json() == cards
    r = await env.client.get(f"/api/v1/spaces/{sid}/memories/today", params={"limit": 11}, headers=h)
    assert r.status_code == 422


async def test_today_cards_prefer_same_season(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    await _upload_trip_photos(env, h, sid)
    async with env.sessionmaker() as db:
        may = await today_cards(db, env.storage, sid, limit=10, today=date(2026, 5, 2))
        nov = await today_cards(db, env.storage, sid, limit=10, today=date(2026, 11, 2))
    assert may and all(c.on_this_day for c in may if c.date.month == 5)
    assert not any(c.on_this_day for c in nov)
    # 4월 서울 일상(±30일)보다 5월 초 기록(±7일)이 먼저
    assert may[0].on_this_day


async def test_thread_detail_and_isolation(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    cards = (
        await env.client.get(f"/api/v1/spaces/{sid}/memories/today", params={"limit": 10}, headers=h)
    ).json()
    tid = next(c["thread_id"] for c in cards if c["kind"] == "chat")

    r = await env.client.get(f"/api/v1/spaces/{sid}/threads/{tid}", headers=h)
    assert r.status_code == 200, r.text
    msgs = r.json()["messages"]
    assert msgs and {m["speaker_role"] for m in msgs} <= {"deceased", "user"}
    assert all("이모" not in m["content"] and m["content"] != "나도 갈래" for m in msgs)

    other = await signup(env.client, "other@example.com", "타인")
    assert (await env.client.get(f"/api/v1/spaces/{sid}/threads/{tid}", headers=other)).status_code == 404
    assert (await env.client.get(f"/api/v1/spaces/{sid}/memories/today", headers=other)).status_code == 404
    # 다른 공간 경로로 남의 대화를 꺼낼 수 없다
    other_sid = int((await create_space(env.client, other))["id"])
    assert (
        await env.client.get(f"/api/v1/spaces/{other_sid}/threads/{tid}", headers=other)
    ).status_code == 404


async def test_today_cards_empty_space(env: Env) -> None:
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    r = await env.client.get(f"/api/v1/spaces/{sid}/memories/today", headers=h)
    assert r.status_code == 200 and r.json() == []
