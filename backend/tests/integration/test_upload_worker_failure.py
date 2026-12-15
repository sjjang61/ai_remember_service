"""Worker 태스크가 실패해도 업로드가 '분석 중'에 멈춰 있지 않아야 한다."""

from __future__ import annotations

from typing import Any

from app.db.models import Upload
from app.workers import tasks as worker_tasks
from app.workers.pipeline import run_task
from tests.conftest import Env, create_space, signup, upload_file

CHAT = "엄마: 밥은 먹었니\n지은: 응 먹었어\n".encode()


async def _status(env: Env, upload_id: int) -> Upload:
    async with env.sessionmaker() as db:
        upload = await db.get(Upload, upload_id)
        assert upload is not None
        return upload


async def test_worker_failure_marks_upload_failed_and_retry_reruns(env: Env) -> None:
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    upload_id = await upload_file(env, h, sid, "chat", "chat.txt", CHAT)
    assert (await _status(env, upload_id)).status == "processing"
    env.tasks.pending.clear()  # 워커가 스토리지 연결 오류로 태스크를 끝내지 못한 상황

    assert env.tasks.deps is not None
    await run_task("mark_upload_failed", env.tasks.deps, {"upload_id": upload_id})
    upload = await _status(env, upload_id)
    assert upload.status == "failed"
    assert upload.error_message and "다시 시도" in upload.error_message

    # '다시 시도' = complete 재호출 → 분석 재개
    r = await env.client.post(f"/api/v1/spaces/{sid}/uploads/{upload_id}/complete", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "processing"
    assert await env.tasks.drain() == ["parse_chat_upload"]
    upload = await _status(env, upload_id)
    assert upload.status == "needs_mapping" and upload.error_message is None


async def test_mark_failed_does_not_override_finished_upload(env: Env) -> None:
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    upload_id = await upload_file(env, h, sid, "chat", "chat.txt", CHAT)
    await env.tasks.drain()
    assert env.tasks.deps is not None
    await run_task("mark_upload_failed", env.tasks.deps, {"upload_id": upload_id})
    assert (await _status(env, upload_id)).status == "needs_mapping"


def test_upload_tasks_mark_failed_after_retries(monkeypatch: Any) -> None:
    calls: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(worker_tasks, "_run", lambda name, **kw: calls.append((name, kw)))
    for task in (
        worker_tasks.parse_chat_upload,
        worker_tasks.ingest_chat_messages,
        worker_tasks.process_photo_upload,
    ):
        assert isinstance(task, worker_tasks.UploadTask)
        task.on_failure(RuntimeError("boom"), "tid", (), {"upload_id": 9}, None)
    assert calls == [("mark_upload_failed", {"upload_id": 9})] * 3
    # 객체 스토리지 연결 오류는 재시도 대상
    from botocore.exceptions import EndpointConnectionError

    assert EndpointConnectionError in worker_tasks.parse_chat_upload.autoretry_for


async def test_reparse_replaces_stale_participants(env: Env) -> None:
    """파서 개선 후 다시 파싱하면 잘못 뽑혔던 이름은 지워지고 새 이름만 남는다."""
    from sqlalchemy import select

    from app.db.models import ChatParticipant

    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    upload_id = await upload_file(env, h, sid, "chat", "chat.txt", CHAT)
    await env.tasks.drain()
    upload = await _status(env, upload_id)
    await env.storage.put(upload.storage_key, "이모: 잘 지내니\n지은: 네\n".encode(), "text/plain")
    assert env.tasks.deps is not None
    await run_task("parse_chat_upload", env.tasks.deps, {"upload_id": upload_id})
    async with env.sessionmaker() as db:
        names = (
            await db.execute(select(ChatParticipant.raw_name).where(ChatParticipant.upload_id == upload_id))
        ).scalars()
        assert sorted(names) == ["이모", "지은"]


async def test_retry_after_mapping_resumes_ingest(env: Env) -> None:
    """화자 매핑 후 분석(임베딩 등)에서 실패하면 '다시 시도'는 매핑을 건너뛰고 분석부터 다시 한다."""
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    upload_id = await upload_file(env, h, sid, "chat", "chat.txt", CHAT)
    await env.tasks.drain()
    parts = (
        await env.client.get(f"/api/v1/spaces/{sid}/participants?upload_id={upload_id}", headers=h)
    ).json()
    role = {"엄마": "deceased", "지은": "user"}
    r = await env.client.put(
        f"/api/v1/spaces/{sid}/participants",
        json={
            "upload_id": upload_id,
            "mappings": [{"participant_id": p["id"], "mapped_role": role[p["raw_name"]]} for p in parts],
        },
        headers=h,
    )
    assert r.status_code in (200, 202), r.text
    env.tasks.pending.clear()  # 분석 태스크가 LLM 설정 오류로 실패한 상황
    assert env.tasks.deps is not None
    await run_task("mark_upload_failed", env.tasks.deps, {"upload_id": upload_id})

    r = await env.client.post(f"/api/v1/spaces/{sid}/uploads/{upload_id}/complete", headers=h)
    assert r.status_code == 200
    ran = await env.tasks.drain()
    assert ran[0] == "ingest_chat_messages" and "parse_chat_upload" not in ran
    assert (await _status(env, upload_id)).status == "done"
