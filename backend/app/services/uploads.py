"""업로드 발급/완료 및 화자 매핑 (CLAUDE.md 8.1-1~3, F-02~F-04)."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.db.models import ChatParticipant, Message, Photo, Upload
from app.ingest.chat_parsers import decode_bytes, parse_chat
from app.ingest.pii import mask_pii
from app.schemas.upload import CHAT_EXT, PHOTO_EXT, ZIP_EXT, PresignCreate, PresignRead
from app.services.access import audit
from app.storage.s3 import PRESIGN_EXPIRES, ObjectStorage, space_prefix
from app.workers.dispatch import enqueue

_EXT_BY_KIND = {"chat": CHAT_EXT, "photo": PHOTO_EXT, "zip": ZIP_EXT}


def safe_filename(name: str) -> str:
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    base = re.sub(r"[^\w.\-가-힣]", "_", base)[:120]
    return base or "file"


async def presign(
    db: AsyncSession, storage: ObjectStorage, space_id: int, user_id: int, body: PresignCreate
) -> PresignRead:
    if not body.filename.lower().endswith(_EXT_BY_KIND[body.kind]):
        raise AppError("지원하지 않는 파일 형식입니다.", code="UNSUPPORTED_FILE_TYPE")
    if body.size_bytes > get_settings().max_upload_bytes:
        raise AppError("파일이 너무 큽니다.", code="FILE_TOO_LARGE")
    key = f"{space_prefix(space_id)}uploads/{uuid.uuid4().hex}/{safe_filename(body.filename)}"
    upload = Upload(
        space_id=space_id,
        uploaded_by=user_id,
        kind=body.kind,
        storage_key=key,
        original_filename=body.filename[:255],
        size_bytes=body.size_bytes,
        status="pending",
    )
    db.add(upload)
    await db.commit()
    url = await storage.presign_put(key, body.content_type)
    return PresignRead(
        upload_id=upload.id,
        upload_url=url,
        headers={"Content-Type": body.content_type},
        expires_in=PRESIGN_EXPIRES,
    )


async def get_upload(db: AsyncSession, space_id: int, upload_id: int) -> Upload:
    upload = await db.get(Upload, upload_id)
    if upload is None or upload.space_id != space_id:
        raise NotFoundError("업로드를 찾을 수 없습니다.", code="UPLOAD_NOT_FOUND")
    return upload


async def _mapping_complete(db: AsyncSession, upload_id: int) -> bool:
    roles = list(
        (
            await db.execute(
                select(ChatParticipant.mapped_role).where(ChatParticipant.upload_id == upload_id)
            )
        ).scalars()
    )
    return roles.count("deceased") == 1 and roles.count("user") >= 1


async def complete(db: AsyncSession, storage: ObjectStorage, space_id: int, upload_id: int) -> Upload:
    upload = await get_upload(db, space_id, upload_id)
    if upload.status not in ("pending", "failed"):
        return upload  # 멱등: 이미 처리 중/완료
    size = await storage.size(upload.storage_key)
    if size is None:
        raise AppError("파일 업로드가 아직 완료되지 않았습니다.", code="UPLOAD_NOT_FOUND_IN_STORAGE")
    upload.size_bytes = size
    upload.status = "processing"
    upload.progress = 0
    upload.error_message = None
    # 화자 매핑까지 마친 뒤 분석 단계에서 실패한 대화는 매핑을 다시 묻지 않고 분석부터 재개한다
    resume_ingest = upload.kind == "chat" and await _mapping_complete(db, upload.id)
    if resume_ingest:
        upload.progress = 40
    await db.commit()
    if resume_ingest:
        enqueue("ingest_chat_messages", upload_id=upload.id)
    elif upload.kind == "chat":
        enqueue("parse_chat_upload", upload_id=upload.id)
    else:
        enqueue("process_photo_upload", upload_id=upload.id)
    return upload


CANCELLABLE = ("pending", "failed")
WORKER_FAILED_MESSAGE = "분석 중 문제가 생겼어요. '다시 시도'를 누르거나 취소 후 다시 올려 주세요."


async def mark_failed(db: AsyncSession, upload_id: int) -> None:
    """Worker 태스크가 재시도 끝에 실패하면 '분석 중'에 멈춰 있지 않도록 실패로 표시한다 (멱등)."""
    upload = await db.get(Upload, upload_id)
    if upload is None or upload.status not in ("pending", "processing"):
        return
    upload.status, upload.error_message = "failed", WORKER_FAILED_MESSAGE
    await db.commit()


async def cancel(
    db: AsyncSession, storage: ObjectStorage, space_id: int, upload_id: int, user_id: int
) -> None:
    """대기 중(또는 실패한) 업로드를 취소한다 — 레코드와 스토리지의 원본 파일을 삭제.

    분석 중이거나 분석 결과(메시지·사진·화자)가 생긴 업로드는 취소할 수 없다
    (결과 삭제는 공간 단위 데이터 파기 절차를 따른다).
    """
    upload = (
        await db.execute(
            select(Upload).where(Upload.id == upload_id, Upload.space_id == space_id).with_for_update()
        )
    ).scalar_one_or_none()
    if upload is None:
        raise NotFoundError("업로드를 찾을 수 없습니다.", code="UPLOAD_NOT_FOUND")
    derived = False
    for model in (ChatParticipant, Message, Photo):
        derived = derived or bool(
            (await db.execute(select(exists().where(model.upload_id == upload.id)))).scalar()
        )
    if upload.status not in CANCELLABLE or derived:
        raise ConflictError("이미 분석이 시작된 자료는 취소할 수 없어요.", code="UPLOAD_NOT_CANCELLABLE")
    # 키는 uploads/{uuid}/{파일명} 형태라 uuid 디렉터리 단위로 지우면 이 업로드의 파일만 삭제된다
    await storage.delete_prefix(upload.storage_key.rsplit("/", 1)[0] + "/")
    audit(db, user_id, "upload.cancelled", "upload", upload.id, status=upload.status, kind=upload.kind)
    await db.delete(upload)
    await db.commit()


async def participants_with_preview(
    db: AsyncSession, storage: ObjectStorage, space_id: int, upload_id: int | None
) -> list[tuple[ChatParticipant, list[str]]]:
    q = select(ChatParticipant).where(ChatParticipant.space_id == space_id)
    if upload_id is not None:
        q = q.where(ChatParticipant.upload_id == upload_id)
    parts = list(
        (
            await db.execute(q.order_by(ChatParticipant.upload_id, ChatParticipant.message_count.desc()))
        ).scalars()
    )
    previews: dict[tuple[int, str], list[str]] = {}
    for uid in {p.upload_id for p in parts}:
        up = await db.get(Upload, uid)
        if up is None:
            continue
        try:
            _, msgs = parse_chat(decode_bytes(await storage.get(up.storage_key)))
        except Exception:
            continue
        for m in msgs:
            lst = previews.setdefault((uid, m.speaker), [])
            if len(lst) < 3 and m.content.strip():
                lst.append(mask_pii(m.content.strip())[:80])
    return [(p, previews.get((p.upload_id, p.raw_name), [])) for p in parts]


async def save_mapping(db: AsyncSession, space_id: int, upload_id: int, mapping: dict[int, str]) -> None:
    upload = await get_upload(db, space_id, upload_id)
    parts = list(
        (await db.execute(select(ChatParticipant).where(ChatParticipant.upload_id == upload.id))).scalars()
    )
    by_id = {p.id: p for p in parts}
    unknown = set(mapping) - set(by_id)
    if unknown:
        raise AppError(
            "알 수 없는 참여자입니다.", code="PARTICIPANT_NOT_FOUND", detail={"ids": sorted(unknown)}
        )
    final = {p.id: mapping.get(p.id, p.mapped_role or "other") for p in parts}
    roles = list(final.values())
    if roles.count("deceased") != 1:
        raise AppError("떠나신 분은 정확히 한 명 선택해 주세요.", code="MAPPING_INVALID")
    if roles.count("user") < 1:
        raise AppError("'나'를 한 명 이상 선택해 주세요.", code="MAPPING_INVALID")
    for pid, role in final.items():
        by_id[pid].mapped_role = role
    upload.status = "processing"
    upload.progress = 40
    await db.commit()
    enqueue("ingest_chat_messages", upload_id=upload.id)
