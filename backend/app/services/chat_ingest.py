"""대화 기록 인제스트 파이프라인 (CLAUDE.md 8.1). Worker에서 실행된다. 모든 단계는 멱등."""

from __future__ import annotations

from collections import Counter

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.timeutil import local_to_utc
from app.db.base import utcnow
from app.db.models import ChatParticipant, ConversationThread, EventThread, Message, Upload
from app.ingest.chat_parsers import UnsupportedChatFormatError, decode_bytes, parse_chat
from app.ingest.chat_parsers.base import RawMessage
from app.ingest.cleaning import chunk_thread, clean_messages, fill_missing_timestamps, split_threads
from app.llm.registry import LLMRegistry
from app.storage.s3 import ObjectStorage
from app.vector.store import CHAT_CHUNKS, VectorPoint, VectorStore, point_id

log = get_logger(__name__)
LABELS = {"deceased": "그 사람", "user": "나"}


async def _load(storage: ObjectStorage, upload: Upload) -> tuple[str, list[RawMessage]]:
    raw = decode_bytes(await storage.get(upload.storage_key))
    fmt, msgs = parse_chat(raw)
    fill_missing_timestamps(msgs, base=upload.created_at)
    return fmt, msgs


async def parse_chat_upload(db: AsyncSession, storage: ObjectStorage, upload_id: int) -> None:
    """1단계: 포맷 감지·파싱 → 화자 목록 저장 → 사용자 매핑 대기(needs_mapping)."""
    upload = await db.get(Upload, upload_id)
    if upload is None:
        return
    try:
        fmt, msgs = await _load(storage, upload)
    except (UnsupportedChatFormatError, ValueError) as exc:
        upload.status, upload.error_message = "failed", str(exc)[:500]
        await db.commit()
        return
    if not msgs:
        upload.status, upload.error_message = "failed", "대화 내용을 찾지 못했습니다."
        await db.commit()
        return
    counts = Counter(m.speaker for m in msgs)
    existing = {
        p.raw_name: p
        for p in (
            await db.execute(select(ChatParticipant).where(ChatParticipant.upload_id == upload.id))
        ).scalars()
    }
    names = {name[:100] for name in counts}
    for raw_name, stale in existing.items():
        if raw_name not in names:  # 파서가 바뀌어 다시 파싱하면 예전 이름은 지운다 (아직 메시지 저장 전)
            await db.delete(stale)
    for name, cnt in counts.items():
        p = existing.get(name[:100])
        if p is None:
            db.add(
                ChatParticipant(
                    space_id=upload.space_id, upload_id=upload.id, raw_name=name[:100], message_count=cnt
                )
            )
        else:
            p.message_count = cnt
    upload.detected_format = fmt
    upload.status = "needs_mapping"
    upload.progress = 30
    await db.commit()
    log.info("ingest.chat_parsed", upload_id=upload.id, format=fmt, messages=len(msgs), speakers=len(counts))


async def ingest_chat_messages(
    db: AsyncSession, storage: ObjectStorage, llm: LLMRegistry, vectors: VectorStore, upload_id: int
) -> int | None:
    """2단계: 매핑 적용 → 정제/PII 마스킹 → 세션 분할 → 저장 → 임베딩. 반환: space_id."""
    upload = await db.get(Upload, upload_id)
    if upload is None:
        return None
    space_id = upload.space_id
    mapping = {
        p.raw_name: p.mapped_role or "other"
        for p in (
            await db.execute(select(ChatParticipant).where(ChatParticipant.upload_id == upload.id))
        ).scalars()
    }
    try:
        _, raw = await _load(storage, upload)
    except (UnsupportedChatFormatError, ValueError) as exc:
        upload.status, upload.error_message = "failed", str(exc)[:500]
        await db.commit()
        return None
    for m in raw:
        if m.sent_at is not None:
            m.sent_at = local_to_utc(m.sent_at)
    cleaned = clean_messages(raw, mapping)

    # 멱등: 이 업로드로 만든 기존 메시지/세션/벡터 제거 후 재생성
    old_threads = select(ConversationThread.id).where(ConversationThread.upload_id == upload.id)
    await db.execute(delete(EventThread).where(EventThread.thread_id.in_(old_threads)))
    await db.execute(delete(Message).where(Message.upload_id == upload.id))
    await db.execute(delete(ConversationThread).where(ConversationThread.upload_id == upload.id))
    await vectors.delete_by(CHAT_CHUNKS, space_id, upload_id=upload.id)
    upload.progress = 55
    await db.commit()

    threads = split_threads(cleaned)
    points_text: list[tuple[str, dict[str, object]]] = []
    for th in threads:
        t = ConversationThread(
            space_id=space_id,
            upload_id=upload.id,
            started_at=th[0].sent_at,
            ended_at=th[-1].sent_at,
            message_count=len(th),
        )
        db.add(t)
        await db.flush()
        db.add_all(
            Message(
                space_id=space_id,
                upload_id=upload.id,
                speaker_role=m.speaker_role,
                sent_at=m.sent_at,
                content=m.content,
                content_type=m.content_type,
                thread_id=t.id,
            )
            for m in th
        )
        for idx, chunk in enumerate(chunk_thread(th, LABELS)):
            points_text.append(
                (
                    chunk,
                    {
                        "space_id": space_id,
                        "upload_id": upload.id,
                        "thread_id": t.id,
                        "chunk_index": idx,
                        "date": th[0].sent_at.date().isoformat(),
                    },
                )
            )
    upload.progress = 75
    await db.commit()

    # 임베딩: 원문은 Qdrant payload에 저장하지 않는다 (MySQL에 암호화 저장, 검색 후 재조립)
    batch = 64
    for i in range(0, len(points_text), batch):
        part = points_text[i : i + batch]
        vecs = await llm.embed([t for t, _ in part])
        await vectors.upsert(
            CHAT_CHUNKS,
            [
                VectorPoint(point_id("chat", p["thread_id"], p["chunk_index"]), v, p)
                for (_, p), v in zip(part, vecs, strict=True)
            ],
        )
    upload.status = "done"
    upload.progress = 100
    upload.updated_at = utcnow()
    await db.commit()
    log.info("ingest.chat_done", upload_id=upload.id, messages=len(cleaned), threads=len(threads))
    return space_id


async def thread_chunks(db: AsyncSession, thread_id: int) -> list[str]:
    from app.ingest.cleaning import CleanMessage

    rows = (
        await db.execute(
            select(Message.speaker_role, Message.sent_at, Message.content, Message.content_type)
            .where(Message.thread_id == thread_id)
            .order_by(Message.sent_at, Message.id)
        )
    ).all()
    msgs = [CleanMessage(r[0], r[1], r[2], r[3]) for r in rows]
    return chunk_thread(msgs, LABELS)
