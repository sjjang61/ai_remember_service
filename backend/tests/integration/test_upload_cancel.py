"""대기 중 업로드 취소 (DELETE /spaces/{id}/uploads/{upload_id})."""

from __future__ import annotations

from sqlalchemy import select

from app.db.models import AuditLog, Upload
from tests.conftest import Env, create_space, signup, upload_file


async def _presign(env: Env, h: dict[str, str], sid: int, name: str = "IMG_0001.jpg") -> tuple[int, str]:
    r = await env.client.post(
        f"/api/v1/spaces/{sid}/uploads/presign",
        json={"kind": "photo", "filename": name, "size_bytes": 10},
        headers=h,
    )
    assert r.status_code == 200, r.text
    return int(r.json()["upload_id"]), r.json()["upload_url"].removeprefix("memory://put/")


async def test_cancel_pending_upload_removes_record_and_file(env: Env) -> None:
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    keep_id, keep_key = await _presign(env, h, sid, "keep.jpg")
    upload_id, key = await _presign(env, h, sid)
    # 브라우저 PUT 이 일부라도 도착한 경우를 가정
    await env.storage.put(key, b"partial", "image/jpeg")
    await env.storage.put(keep_key, b"other", "image/jpeg")

    r = await env.client.delete(f"/api/v1/spaces/{sid}/uploads/{upload_id}", headers=h)
    assert r.status_code == 204, r.text

    assert (await env.client.get(f"/api/v1/spaces/{sid}/uploads/{upload_id}", headers=h)).status_code == 404
    assert [u["id"] for u in (await env.client.get(f"/api/v1/spaces/{sid}/uploads", headers=h)).json()] == [
        keep_id
    ]
    assert key not in env.storage.objects
    assert keep_key in env.storage.objects  # 다른 업로드 파일은 그대로
    # 취소 후 늦게 도착한 complete 는 404
    r = await env.client.post(f"/api/v1/spaces/{sid}/uploads/{upload_id}/complete", headers=h)
    assert r.status_code == 404
    async with env.sessionmaker() as db:
        logs = (
            (await db.execute(select(AuditLog).where(AuditLog.action == "upload.cancelled"))).scalars().all()
        )
        assert [log.target_id for log in logs] == [upload_id]


async def test_cancel_failed_upload_without_results(env: Env) -> None:
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    upload_id, _ = await _presign(env, h, sid)
    async with env.sessionmaker() as db:
        upload = await db.get(Upload, upload_id)
        assert upload is not None
        upload.status = "failed"
        await db.commit()
    r = await env.client.delete(f"/api/v1/spaces/{sid}/uploads/{upload_id}", headers=h)
    assert r.status_code == 204


async def test_cannot_cancel_analyzed_upload(env: Env) -> None:
    h = await signup(env.client)
    sid = int((await create_space(env.client, h))["id"])
    data = "엄마: 밥은 먹었니\n지은: 응 먹었어\n".encode()
    upload_id = await upload_file(env, h, sid, "chat", "chat.txt", data)
    await env.tasks.drain()  # 파싱 → needs_mapping (화자 레코드 생성)
    r = await env.client.delete(f"/api/v1/spaces/{sid}/uploads/{upload_id}", headers=h)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "UPLOAD_NOT_CANCELLABLE"


async def test_cancel_permissions(env: Env) -> None:
    owner = await signup(env.client)
    sid = int((await create_space(env.client, owner))["id"])
    upload_id, _ = await _presign(env, owner, sid)

    other = await signup(env.client, "other@example.com", "타인")
    r = await env.client.delete(f"/api/v1/spaces/{sid}/uploads/{upload_id}", headers=other)
    assert r.status_code == 404

    viewer = await signup(env.client, "viewer@example.com", "동생")
    r = await env.client.post(
        f"/api/v1/spaces/{sid}/members", json={"email": "viewer@example.com", "role": "viewer"}, headers=owner
    )
    assert r.status_code == 201
    r = await env.client.delete(f"/api/v1/spaces/{sid}/uploads/{upload_id}", headers=viewer)
    assert r.status_code == 403

    # 다른 공간의 id 로는 찾을 수 없다
    sid2 = int((await create_space(env.client, other))["id"])
    r = await env.client.delete(f"/api/v1/spaces/{sid2}/uploads/{upload_id}", headers=other)
    assert r.status_code == 404
