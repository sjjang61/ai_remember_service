"""권한/격리(404·403), 보관(읽기 전용), 삭제(파기), 이용시간·레이트리밋, 관리자 LLM 설정."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select

from app.db.base import utcnow
from app.db.models import AuditLog, DeletionRequest, Message, UsageDaily, User
from tests.conftest import Env, create_space, parse_sse, signup, upload_file
from tests.integration.test_api_flow import _setup_space_with_chat, _upload_trip_photos


async def test_other_user_gets_404_everywhere(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    session = (await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={}, headers=h)).json()
    other = await signup(env.client, "other@example.com", "타인")
    for path in [
        f"/api/v1/spaces/{sid}",
        f"/api/v1/spaces/{sid}/persona",
        f"/api/v1/spaces/{sid}/memories",
        f"/api/v1/spaces/{sid}/participants",
        f"/api/v1/spaces/{sid}/analysis",
        f"/api/v1/chat/sessions/{session['id']}/messages",
        f"/api/v1/chat/sessions/{session['id']}/export",
    ]:
        r = await env.client.get(path, headers=other)
        assert r.status_code == 404, path
        assert r.json()["error"]["code"] in ("SPACE_NOT_FOUND", "SESSION_NOT_FOUND")
    r = await env.client.post(
        f"/api/v1/chat/sessions/{session['id']}/messages", json={"content": "hi"}, headers=other
    )
    assert r.status_code == 404
    assert (await env.client.get(f"/api/v1/spaces/{sid}")).status_code == 401


async def test_vector_search_is_space_isolated(env: Env) -> None:
    _, sid1 = await _setup_space_with_chat(env)
    h2 = await signup(env.client, "b@example.com", "민수")
    sid2 = int((await create_space(env.client, h2, deceased_name="박철수", deceased_nickname="아빠"))["id"])
    vec = (await env.llm.embed(["제주 바다"]))[0]
    assert await env.vectors.search("chat_chunks", sid1, vec)
    assert await env.vectors.search("chat_chunks", sid2, vec) == []


async def test_member_roles(env: Env) -> None:
    owner, sid = await _setup_space_with_chat(env)
    viewer = await signup(env.client, "viewer@example.com", "동생")
    editor = await signup(env.client, "editor@example.com", "오빠")
    for email, role in (("viewer@example.com", "viewer"), ("editor@example.com", "editor")):
        r = await env.client.post(
            f"/api/v1/spaces/{sid}/members", json={"email": email, "role": role}, headers=owner
        )
        assert r.status_code == 201
    assert (await env.client.get(f"/api/v1/spaces/{sid}/memories", headers=viewer)).status_code == 200
    # viewer는 대화/수정 불가 (403)
    r = await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={}, headers=viewer)
    assert r.status_code == 403 and r.json()["error"]["code"] == "SPACE_FORBIDDEN"
    assert (
        await env.client.patch(f"/api/v1/spaces/{sid}", json={"relation": "엄마"}, headers=viewer)
    ).status_code == 403
    # editor는 대화 가능하지만, 세션은 본인만 볼 수 있음
    s = (await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={}, headers=editor)).json()
    assert (
        await env.client.get(f"/api/v1/chat/sessions/{s['id']}/messages", headers=owner)
    ).status_code == 404
    # editor는 초대 불가 (owner만)
    r = await env.client.post(
        f"/api/v1/spaces/{sid}/members", json={"email": "x@example.com"}, headers=editor
    )
    assert r.status_code == 403


async def test_farewell_archives_space_read_only(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    r = await env.client.post(
        f"/api/v1/spaces/{sid}/farewell", json={"content": "엄마 고마웠어", "archive_space": True}, headers=h
    )
    assert r.status_code == 201 and r.json()["space_status"] == "archived"
    letters = (await env.client.get(f"/api/v1/spaces/{sid}/farewell", headers=h)).json()
    assert letters[0]["content"] == "엄마 고마웠어"
    r = await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={}, headers=h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "SPACE_ARCHIVED"
    r = await env.client.post(
        f"/api/v1/spaces/{sid}/uploads/presign",
        json={"kind": "chat", "filename": "a.txt", "size_bytes": 1},
        headers=h,
    )
    assert r.status_code == 403
    assert (await env.client.get(f"/api/v1/spaces/{sid}/memories", headers=h)).status_code == 200


async def test_owner_delete_purges_everything(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    await _upload_trip_photos(env, h, sid)
    await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={}, headers=h)
    assert env.storage.objects and env.vectors.data["memory_events"]

    r = await env.client.delete(f"/api/v1/spaces/{sid}", headers=h)
    assert r.status_code == 202 and r.json()["status"] == "pending"
    # 즉시 접근 차단
    assert (await env.client.get(f"/api/v1/spaces/{sid}", headers=h)).status_code == 404
    assert await env.tasks.drain() == ["purge_space"]

    assert not [k for k in env.storage.objects if k.startswith(f"spaces/{sid}/")]
    assert not any(p.payload["space_id"] == sid for c in env.vectors.data.values() for p in c.values())
    async with env.sessionmaker() as db:
        assert (await db.execute(select(func.count()).select_from(Message))).scalar() == 0
        req = (await db.execute(select(DeletionRequest))).scalar_one()
        assert req.status == "done" and req.completed_at is not None
        actions = set((await db.execute(select(AuditLog.action))).scalars())
        assert {"space.delete_requested", "space.purged"} <= actions
    assert (await env.client.get("/api/v1/spaces", headers=h)).json() == []


async def test_non_owner_delete_creates_request(env: Env) -> None:
    owner, sid = await _setup_space_with_chat(env)
    editor = await signup(env.client, "editor@example.com", "오빠")
    await env.client.post(
        f"/api/v1/spaces/{sid}/members", json={"email": "editor@example.com", "role": "editor"}, headers=owner
    )
    r = await env.client.delete(f"/api/v1/spaces/{sid}", headers=editor)
    assert r.status_code == 202 and r.json()["status"] == "awaiting_owner"
    assert env.tasks.pending == []
    space = (await env.client.get(f"/api/v1/spaces/{sid}", headers=owner)).json()
    assert space["status"] == "active" and space["pending_deletion_requests"] == 1


async def test_account_deletion(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    assert (await env.client.delete("/api/v1/me", headers=h)).status_code == 204
    await env.tasks.drain()
    assert (await env.client.get("/api/v1/me", headers=h)).status_code == 401
    async with env.sessionmaker() as db:
        u = (await db.execute(select(User))).scalar_one()
        assert u.email.startswith("deleted-") and u.deleted_at is not None
    r = await env.client.post(
        "/api/v1/auth/login", json={"email": "user@example.com", "password": "password123"}
    )
    assert r.status_code == 401


async def test_usage_break_notice_once(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    await env.client.put("/api/v1/me/settings", json={"daily_limit_minutes": 5}, headers=h)
    async with env.sessionmaker() as db:
        u = (await db.execute(select(User))).scalar_one()
        from app.services.safety.usage import local_today

        db.add(UsageDaily(user_id=u.id, date=local_today(), chat_minutes=10, turn_count=40))
        await db.commit()
    s = (await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={}, headers=h)).json()
    first = parse_sse(
        (
            await env.client.post(
                f"/api/v1/chat/sessions/{s['id']}/messages", json={"content": "안녕"}, headers=h
            )
        ).text
    )
    notices = [d for e, d in first if e == "notice"]
    assert notices and notices[0]["kind"] == "break_suggestion"
    second = parse_sse(
        (
            await env.client.post(
                f"/api/v1/chat/sessions/{s['id']}/messages", json={"content": "또"}, headers=h
            )
        ).text
    )
    assert not [d for e, d in second if e == "notice"]
    usage = (await env.client.get("/api/v1/me/usage", headers=h)).json()
    assert usage["over_limit"] and usage["daily_limit_minutes"] == 5


async def test_counseling_notice_after_repeated_overuse(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    async with env.sessionmaker() as db:
        u = (await db.execute(select(User))).scalar_one()
        from app.services.safety.usage import local_today

        for d in range(8):
            db.add(
                UsageDaily(
                    user_id=u.id, date=local_today() - timedelta(days=d), chat_minutes=90, turn_count=50
                )
            )
        await db.commit()
    s = (await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={}, headers=h)).json()
    events = parse_sse(
        (
            await env.client.post(
                f"/api/v1/chat/sessions/{s['id']}/messages", json={"content": "안녕"}, headers=h
            )
        ).text
    )
    assert "counseling" in [d["kind"] for e, d in events if e == "notice"]


async def test_rate_limit(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    s = (await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={}, headers=h)).json()
    from app.core.config import get_settings

    for _ in range(get_settings().chat_rate_limit_per_minute):
        r = await env.client.post(
            f"/api/v1/chat/sessions/{s['id']}/messages", json={"content": "안녕"}, headers=h
        )
        assert r.status_code == 200
    r = await env.client.post(
        f"/api/v1/chat/sessions/{s['id']}/messages", json={"content": "안녕"}, headers=h
    )
    assert r.status_code == 429 and r.json()["error"]["code"] == "RATE_LIMITED"


async def test_end_session_saves_summary(env: Env) -> None:
    h, sid = await _setup_space_with_chat(env)
    s = (await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={}, headers=h)).json()
    for t in ("안녕", "오늘 회사 갔어"):
        await env.client.post(f"/api/v1/chat/sessions/{s['id']}/messages", json={"content": t}, headers=h)
    assert (await env.client.post(f"/api/v1/chat/sessions/{s['id']}/end", headers=h)).status_code == 204
    r = await env.client.post(f"/api/v1/chat/sessions/{s['id']}/messages", json={"content": "또"}, headers=h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "SESSION_ENDED"
    # 다음 세션 프롬프트에 이전 대화 요약 포함
    s2 = (await env.client.post(f"/api/v1/spaces/{sid}/chat/sessions", json={}, headers=h)).json()
    await env.client.post(f"/api/v1/chat/sessions/{s2['id']}/messages", json={"content": "안녕"}, headers=h)
    assert "이전 대화 요약" in env.fake.calls[-1][0].content


async def test_admin_llm_settings(env: Env) -> None:
    h = await signup(env.client)
    assert (await env.client.get("/api/v1/admin/llm-settings", headers=h)).status_code == 403
    async with env.sessionmaker() as db:
        u = (await db.execute(select(User))).scalar_one()
        u.is_admin = True
        await db.commit()
    body = {"overrides": [{"task": "embedding", "provider": "claude"}]}
    r = await env.client.put("/api/v1/admin/llm-settings", json=body, headers=h)
    assert r.status_code == 400 and r.json()["error"]["code"] == "LLM_EMBEDDING_UNSUPPORTED"
    body = {
        "overrides": [
            {"task": "persona_chat", "provider": "fake", "model": "m-1", "params": {"temperature": 0.5}}
        ]
    }
    r = await env.client.put("/api/v1/admin/llm-settings", json=body, headers=h)
    assert r.status_code == 200 and r.json()["overrides"][0]["model"] == "m-1"
    from app.llm.base import LLMTask

    _, cfg = env.llm.for_task(LLMTask.PERSONA_CHAT)
    assert cfg.model == "m-1" and cfg.temperature == 0.5


async def test_upload_validation(env: Env) -> None:
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    r = await env.client.post(
        f"/api/v1/spaces/{sid}/uploads/presign",
        json={"kind": "chat", "filename": "x.exe", "size_bytes": 10},
        headers=h,
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"
    # 스토리지에 파일이 없으면 complete 거부
    r = await env.client.post(
        f"/api/v1/spaces/{sid}/uploads/presign",
        json={"kind": "chat", "filename": "a.txt", "size_bytes": 10},
        headers=h,
    )
    uid = r.json()["upload_id"]
    r = await env.client.post(f"/api/v1/spaces/{sid}/uploads/{uid}/complete", headers=h)
    assert r.status_code == 400
    # 지원하지 않는 내용은 failed
    up = await upload_file(env, h, sid, "chat", "b.txt", "형식 없는 글\n그냥 문장\n또 문장".encode())
    await env.tasks.drain()
    assert (await env.client.get(f"/api/v1/spaces/{sid}/uploads/{up}", headers=h)).json()[
        "status"
    ] == "failed"
    # 프로필 이미지 키는 같은 공간 prefix만 허용
    r = await env.client.patch(
        f"/api/v1/spaces/{sid}", json={"profile_image_key": "spaces/999/profile/x.jpg"}, headers=h
    )
    assert r.status_code == 400


async def test_refresh_token(env: Env) -> None:
    r = await env.client.post(
        "/api/v1/auth/signup", json={"email": "r@example.com", "password": "password123", "nickname": "r"}
    )
    tokens = r.json()
    r = await env.client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 200
    # access 토큰을 refresh로 쓰면 거부
    r = await env.client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert r.status_code == 401


_ = (utcnow, upload_file)
