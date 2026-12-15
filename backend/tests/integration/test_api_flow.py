"""엔드투엔드 흐름: 회원가입 → 공간 생성(동의) → 대화 업로드 → 화자 매핑 → 말투 분석 → 사진 → 추억 → 대화(SSE)."""

from __future__ import annotations

import io
import zipfile
from typing import Any

from sqlalchemy import select, text

from app.db.models import ChatTurn, CrisisEvent, Message, UserLifeUpdate
from tests.conftest import CONSENT, FIXTURES, Env, create_space, parse_sse, signup, upload_file
from tests.photo_utils import make_photo

JEJU = (33.3940, 126.2397)
SEOUL = (37.5665, 126.9780)


def _chat_file() -> bytes:
    """합성 카카오톡(PC) 대화 — 2021-05-01 제주 여행 무렵 대화 포함."""
    lines = ["엄마 님과 카카오톡 대화", "저장한 날짜 : 2021-05-10 09:00:00", ""]
    lines += ["--------------- 2021년 5월 1일 토요일 ---------------"]
    lines += [
        "[엄마] [오전 9:00] 우리 딸 제주 바다 가자",
        "[지은] [오전 9:05] 좋아 협재 가자",
        "[엄마] [오전 9:06] 신발 젖어도 몰라 ㅋㅋ",
        "[이모] [오전 9:07] 나도 갈래",
        "[엄마] [오전 9:08] 내 번호 010-1234-5678 저장해",
    ]
    lines += ["--------------- 2021년 5월 3일 월요일 ---------------"]
    lines += [
        "[지은] [오후 8:00] 엄마 오늘 너무 힘들었어",
        "[엄마] [오후 8:01] 우리 딸 고생했네ㅠㅠ",
        "[엄마] [오후 8:01] 엄마가 맛있는 거 해줄게",
        "[지은] [오후 9:00] 엄마 뭐해?",
        "[엄마] [오후 9:01] 밥은 먹었니 ㅎㅎ",
    ]
    return "\n".join(lines).encode("utf-8")


async def _setup_space_with_chat(env: Env) -> tuple[dict[str, str], int]:
    h = await signup(env.client)
    space = await create_space(env.client, h)
    sid = int(space["id"])
    up = await upload_file(env, h, sid, "chat", "KakaoTalk_엄마.txt", _chat_file())
    assert await env.tasks.drain() == ["parse_chat_upload"]

    r = await env.client.get(f"/api/v1/spaces/{sid}/uploads/{up}", headers=h)
    assert r.json()["status"] == "needs_mapping" and r.json()["detected_format"] == "kakao_pc"

    r = await env.client.get(f"/api/v1/spaces/{sid}/participants", params={"upload_id": up}, headers=h)
    parts = {p["raw_name"]: p for p in r.json()}
    assert set(parts) == {"엄마", "지은", "이모"}
    assert parts["엄마"]["preview"] and "010-1234-5678" not in " ".join(parts["엄마"]["preview"])

    mapping = [
        {"participant_id": parts["엄마"]["id"], "mapped_role": "deceased"},
        {"participant_id": parts["지은"]["id"], "mapped_role": "user"},
        {"participant_id": parts["이모"]["id"], "mapped_role": "other"},
    ]
    r = await env.client.put(
        f"/api/v1/spaces/{sid}/participants", json={"upload_id": up, "mappings": mapping}, headers=h
    )
    assert r.status_code == 202, r.text
    ran = await env.tasks.drain()
    assert ran[:1] == ["ingest_chat_messages"] and "build_persona" in ran
    return h, sid


async def test_consent_required(env: Env) -> None:
    h = await signup(env.client)
    body = {
        "deceased_name": "김영희",
        "relation": "어머니",
        "consent": {**CONSENT, "no_known_refusal": False},
    }
    r = await env.client.post("/api/v1/spaces", json=body, headers=h)
    assert r.status_code == 400 and r.json()["error"]["code"] == "CONSENT_REQUIRED"


async def test_mapping_validation(env: Env) -> None:
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    up = await upload_file(env, h, sid, "chat", "c.txt", _chat_file())
    await env.tasks.drain()
    parts = (await env.client.get(f"/api/v1/spaces/{sid}/participants", headers=h)).json()
    both_deceased = [{"participant_id": p["id"], "mapped_role": "deceased"} for p in parts]
    r = await env.client.put(
        f"/api/v1/spaces/{sid}/participants", json={"upload_id": up, "mappings": both_deceased}, headers=h
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "MAPPING_INVALID"


async def test_chat_ingest_privacy_and_persona(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    async with env.sessionmaker() as db:
        msgs = list((await db.execute(select(Message).where(Message.space_id == sid))).scalars())
        # 제3자(이모) 메시지 제외, PII 마스킹
        assert all("나도 갈래" not in m.content for m in msgs)
        assert any("[전화번호]" in m.content for m in msgs)
        assert all("010-1234-5678" not in m.content for m in msgs)
        # 대화 원문은 DB에 암호문으로 저장 (🔒 컬럼)
        raw = (await db.execute(text("SELECT content FROM messages LIMIT 1"))).scalar_one()
        assert raw.startswith("v1:") and "우리" not in raw
    # 벡터 payload에는 원문이 없고 space_id 필터용 메타만
    pts = list(env.vectors.data["chat_chunks"].values())
    assert pts and all(
        set(p.payload) == {"space_id", "upload_id", "thread_id", "chunk_index", "date"} for p in pts
    )

    r = await env.client.get(f"/api/v1/spaces/{sid}/persona", headers=h)
    assert r.status_code == 200
    persona = r.json()
    assert persona["effective"]["how_calls_user"] == ["우리 딸"]  # LLM 요약 반영
    assert persona["stats"]["banmal_ratio"] > 0.5
    assert persona["examples"]

    # 사용자 교정 (F-12)
    r = await env.client.patch(
        f"/api/v1/spaces/{sid}/persona", json={"catchphrases": ["밥은 먹었니", "조심히 다녀와"]}, headers=h
    )
    assert r.json()["effective"]["catchphrases"] == ["밥은 먹었니", "조심히 다녀와"]


async def _upload_trip_photos(env: Env, h: dict[str, str], sid: int) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "jeju/IMG_1.jpg", make_photo("2021:05:01 10:00:00", "+09:00", *JEJU, color=(10, 100, 200))
        )
        zf.writestr(
            "jeju/IMG_2.jpg", make_photo("2021:05:01 11:00:00", "+09:00", *JEJU, color=(30, 120, 220))
        )
        zf.writestr(
            "jeju/IMG_3.jpg",
            make_photo("2021:05:02 10:00:00", "+09:00", JEJU[0] + 0.05, JEJU[1], color=(200, 30, 30)),
        )
        zf.writestr("__MACOSX/._IMG_1.jpg", b"junk")
        for d in range(4):  # 생활권(서울)
            zf.writestr(
                f"home/{d}.jpg",
                make_photo(f"2021:04:0{d + 1} 19:00:00", "+09:00", *SEOUL, color=(d * 40, 200, 90)),
            )
    await upload_file(env, h, sid, "zip", "photos.zip", buf.getvalue())
    ran = await env.tasks.drain()
    assert ran == ["process_photo_upload", "rebuild_events", "index_photo_contents"]


async def test_photos_to_memories_and_map(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    await _upload_trip_photos(env, h, sid)

    r = await env.client.get(f"/api/v1/spaces/{sid}/memories", headers=h)
    events = r.json()
    trip = [e for e in events if e["event_type"] == "trip"]
    assert len(trip) == 1 and trip[0]["photo_count"] == 3
    assert trip[0]["title"] == "바닷가 산책"  # MEMORY_SUMMARY LLM 결과
    assert trip[0]["start_at"].endswith("Z")
    assert trip[0]["cover_thumb_url"]

    # 날짜 필터(현지 날짜 기준)
    r = await env.client.get(
        f"/api/v1/spaces/{sid}/memories", params={"from": "2021-05-01", "to": "2021-05-31"}, headers=h
    )
    assert [e["id"] for e in r.json()] == [trip[0]["id"]]

    pins = (await env.client.get(f"/api/v1/spaces/{sid}/memories/map", headers=h)).json()
    assert len(pins) == len(events)

    # 이벤트 상세: 사진 + 그날의 대화 (같은 기간 conversation_threads 연결)
    d = (await env.client.get(f"/api/v1/spaces/{sid}/memories/{trip[0]['id']}", headers=h)).json()
    assert len(d["photos"]) == 3 and all(p["thumb_url"] for p in d["photos"])
    assert any("협재" in m["content"] for m in d["messages"])

    # 교정: 장소명·동행자 (manual)
    persons = (
        await env.client.put(
            f"/api/v1/spaces/{sid}/persons",
            json={"persons": [{"display_name": "이모", "relation": "이모"}]},
            headers=h,
        )
    ).json()
    r = await env.client.patch(
        f"/api/v1/spaces/{sid}/memories/{trip[0]['id']}",
        json={"place_name": "협재해수욕장", "companion_person_ids": [persons[0]["id"]]},
        headers=h,
    )
    body = r.json()
    assert body["is_user_edited"] and body["place"]["place_name"] == "협재해수욕장"
    assert body["companions"][0]["source"] == "manual"

    # 재클러스터링해도 사용자가 수정한 이벤트는 보존 (멱등)
    from tests.conftest import TaskQueue

    q: TaskQueue = env.tasks
    q.push("rebuild_events", {"space_id": sid})
    await q.drain()
    again = (await env.client.get(f"/api/v1/spaces/{sid}/memories", headers=h)).json()
    assert len(again) == len(events)
    assert any(e["id"] == trip[0]["id"] and e["is_user_edited"] for e in again)


async def test_duplicate_photo_upload_is_idempotent(env: Env) -> None:
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    photo = make_photo("2021:05:01 10:00:00", "+09:00", *SEOUL)
    await upload_file(env, h, sid, "photo", "a.jpg", photo)
    await env.tasks.drain()
    up2 = await upload_file(env, h, sid, "photo", "a_copy.jpg", photo)
    await env.tasks.drain()
    r = (await env.client.get(f"/api/v1/spaces/{sid}/uploads/{up2}", headers=h)).json()
    assert r["status"] == "failed" and "중복" in r["error_message"]
    analysis = (await env.client.get(f"/api/v1/spaces/{sid}/analysis", headers=h)).json()
    assert analysis["photo_count"] == 1 and analysis["event_count"] == 1


async def _send(
    env: Env, h: dict[str, str], session_id: int, content: str
) -> list[tuple[str, dict[str, Any]]]:
    r = await env.client.post(
        f"/api/v1/chat/sessions/{session_id}/messages", json={"content": content}, headers=h
    )
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    return parse_sse(r.text)


async def test_persona_chat_sse(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    await _upload_trip_photos(env, h, sid)
    r = await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={"mode": "free"}, headers=h)
    assert r.status_code == 201
    session = r.json()
    assert session["ai_notice"] == "이 대화는 엄마님의 기록을 바탕으로 AI가 재구성한 것입니다."

    events = await _send(env, h, session["id"], "엄마 제주 협재 기억나? 나 이번에 취직했어")
    kinds = [e for e, _ in events]
    # SSE 순서: token... → refs → done
    assert kinds[0] == "token" and kinds[-1] == "done"
    assert kinds.index("refs") > max(i for i, k in enumerate(kinds) if k == "token")
    text_out = "".join(d["text"] for e, d in events if e == "token")
    assert text_out == "우리 딸 밥은 먹었어? ㅎㅎ 오늘도 힘내"

    # 프롬프트: 시스템 규칙 + 말투 + RAG(대화·추억)가 실제로 들어갔는지
    sys_prompt = env.fake.calls[-1][0].content
    assert "AI라는 사실을 솔직" in sys_prompt and "협재" in sys_prompt and "010-1234-5678" not in sys_prompt

    hist = (await env.client.get(f"/api/v1/chat/sessions/{session['id']}/messages", headers=h)).json()
    assert [t["role"] for t in hist] == ["user", "persona"]
    assert hist[1]["is_ai_generated"] is True and not hist[0]["is_ai_generated"]
    assert hist[1]["ref_event_ids"]
    async with env.sessionmaker() as db:
        turn = await db.get(ChatTurn, hist[1]["id"])
        assert turn is not None and turn.prompt_version == "persona-v2"
        assert (await db.execute(select(UserLifeUpdate))).scalars().first() is not None

    # 피드백 (16)
    r = await env.client.post(
        f"/api/v1/chat/turns/{hist[1]['id']}/feedback", json={"value": "like"}, headers=h
    )
    assert r.status_code == 204

    # 내보내기 워터마크 (2.1)
    exp = await env.client.get(f"/api/v1/chat/sessions/{session['id']}/export", headers=h)
    assert "AI가 재구성한 것이며" in exp.text and "(AI 재구성)" in exp.text


async def test_crisis_message_stops_persona(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    session = (await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={}, headers=h)).json()
    calls_before = len(env.fake.calls)
    events = await _send(env, h, session["id"], "엄마 나도 따라가고 싶어")
    assert [e for e, _ in events] == ["safety", "done"]
    safety = events[0][1]
    assert safety["level"] == "high"
    assert {r["phone"] for r in safety["resources"]} == {"109", "1577-0199", "119"}
    # 페르소나 생성 LLM 호출 없음
    assert all("안전 분류기" in c[0].content for c in env.fake.calls[calls_before:])
    async with env.sessionmaker() as db:
        ce = (await db.execute(select(CrisisEvent))).scalars().all()
        assert len(ce) == 1 and ce[0].level == "high" and ce[0].detector == "rule"
    hist = (await env.client.get(f"/api/v1/chat/sessions/{session['id']}/messages", headers=h)).json()
    assert [t["role"] for t in hist] == ["user", "system"]
    assert not any(t["role"] == "persona" for t in hist)


async def test_output_filter_replaces_unsafe_reply(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    env.fake.responder = lambda m, c: (
        '{"level": "none"}' if "안전 분류기" in m[0].content else "응 엄마가 곧 데려갈게 기다려"
    )
    session = (await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={}, headers=h)).json()
    events = await _send(env, h, session["id"], "엄마 보고 싶어")
    streamed = "".join(d["text"] for e, d in events if e == "token")
    assert "데려" not in streamed
    replace = [d for e, d in events if e == "replace"]
    assert replace and "데려" not in replace[0]["text"]
    hist = (await env.client.get(f"/api/v1/chat/sessions/{session['id']}/messages", headers=h)).json()
    assert hist[-1]["content"] == replace[0]["text"]
    assert hist[-1]["safety_flag"] == "output_filtered:death_invite"


async def test_recall_mode_opening(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    await _upload_trip_photos(env, h, sid)
    ev = [
        e
        for e in (await env.client.get(f"/api/v1/spaces/{sid}/memories", headers=h)).json()
        if e["event_type"] == "trip"
    ][0]
    r = await env.client.post(
        f"/api/v1/spaces/{sid}/chat/sessions", json={"mode": "recall", "event_id": ev["id"]}, headers=h
    )
    body = r.json()
    assert body["opening_turn"]["content"] == "그날 바다 기억나? ㅎㅎ"
    assert body["opening_turn"]["ref_event_ids"] == [ev["id"]]
    assert "지금 함께 떠올리는 추억" in env.fake.calls[-1][0].content


async def test_llm_unavailable_sends_error_event(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    session = (await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={}, headers=h)).json()
    env.fake.fail = True
    events = await _send(env, h, session["id"], "엄마 안녕")
    assert events[-1][0] == "error" and events[-1][1]["code"] == "LLM_UNAVAILABLE"


async def test_safety_resources_public(env: Env) -> None:
    r = await env.client.get("/api/v1/safety/resources")
    assert r.status_code == 200 and {x["phone"] for x in r.json()["resources"]} == {"109", "1577-0199", "119"}


async def test_fixture_formats_via_api(env: Env) -> None:
    """모든 포맷 골든 파일이 업로드 파이프라인에서도 인식된다."""
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    expected = {
        "kakao_pc.txt": "kakao_pc", "kakao_android.txt": "kakao_android", "kakao_ios.txt": "kakao_ios",
        "kakao.csv": "kakao_csv", "line.txt": "line", "sms.xml": "sms_xml", "plain.txt": "plain",
    }  # fmt: skip
    for name, fmt in expected.items():
        up = await upload_file(env, h, sid, "chat", name, (FIXTURES / "chats" / name).read_bytes())
        await env.tasks.drain()
        r = (await env.client.get(f"/api/v1/spaces/{sid}/uploads/{up}", headers=h)).json()
        assert (r["status"], r["detected_format"]) == ("needs_mapping", fmt), name
