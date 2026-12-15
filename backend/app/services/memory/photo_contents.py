"""사진 내용 분석 (CLAUDE.md 8.3-4). Worker에서 실행, 멱등 — 이미 처리한 사진은 건너뛰고, 중간에 실패해도 다음 실행이 이어서 처리한다.

1. 로컬 CLIP: 썸네일(400px, GPS 제거) → 벡터 → Qdrant `photo_contents`. 외부 전송 없음.
2. (Opt-in) 비전 LLM 장면 설명: 공간의 `photo_caption_opt_in` 이 켜진 경우에만. 꺼지면 기존 설명과 벡터를 지운다.
"""

from __future__ import annotations

import re

from botocore.exceptions import ClientError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.base import utcnow
from app.db.models import EventPhoto, MemoryEvent, MemorySpace, Photo, Place
from app.ingest.pii import mask_pii
from app.llm.base import LLMContentFilteredError, LLMError
from app.llm.registry import LLMRegistry
from app.services.memory.events import index_event, place_label
from app.storage.s3 import ObjectStorage
from app.vector.store import PHOTO_CAPTIONS, PHOTO_CONTENTS, VectorPoint, VectorStore, point_id
from app.vision.encoder import BASELINE_TEXT, ImageTextEncoder, aembed_images, aembed_texts

log = get_logger(__name__)

BATCH = 16
MAX_CAPTION_CHARS = 200
THUMB_MIME = "image/webp"

CAPTION_INSTRUCTION = (
    "이 사진에 보이는 장면을 한국어 1~2문장(80자 이내)으로 담백하게 설명하세요. "
    "장소의 종류, 사물, 음식, 활동, 계절·날씨, 분위기를 중심으로 쓰세요. "
    "사람이 있으면 '두 사람', '아이 한 명'처럼 수와 하는 일만 말하고, 누구인지 추측하거나 "
    "이름·나이·외모·인종·건강 상태를 추정하지 마세요. 사진 속 글자(이름, 번호, 주소)는 옮겨 적지 마세요. "
    "설명 문장만 출력하세요."
)


async def _thumb(storage: ObjectStorage, key: str) -> bytes | None:
    """썸네일이 지워졌으면 None (연결 오류는 그대로 올려 태스크 재시도)."""
    try:
        return await storage.get(key)
    except KeyError:
        return None
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return None
        raise


def _dot(a: list[float], b: list[float]) -> float:
    return round(sum(x * y for x, y in zip(a, b, strict=False)), 4)


def clean_caption(text: str) -> str | None:
    text = re.sub(r"\s+", " ", text).strip().strip('"').strip()
    if not text:
        return None
    return mask_pii(text)[:MAX_CAPTION_CHARS]


async def _index_clip(
    db: AsyncSession,
    storage: ObjectStorage,
    vectors: VectorStore,
    encoder: ImageTextEncoder,
    space_id: int,
) -> int:
    await vectors.ensure_collection(PHOTO_CONTENTS, encoder.dim)
    todo = list(
        (
            await db.execute(
                select(Photo)
                .where(
                    Photo.space_id == space_id,
                    Photo.content_indexed_at.is_(None),
                    Photo.thumb_key.is_not(None),
                )
                .order_by(Photo.id)
            )
        ).scalars()
    )
    if not todo:
        return 0
    base_vec = (await aembed_texts(encoder, [BASELINE_TEXT]))[0]
    done = 0
    for i in range(0, len(todo), BATCH):
        batch = todo[i : i + BATCH]
        thumbs: list[tuple[Photo, bytes]] = []
        for p in batch:
            data = await _thumb(storage, str(p.thumb_key))
            if data is None:
                p.content_indexed_at = utcnow()  # 썸네일이 없으면 다시 시도하지 않는다
            else:
                thumbs.append((p, data))
        if thumbs:
            vecs = await aembed_images(encoder, [b for _, b in thumbs])
            await vectors.upsert(
                PHOTO_CONTENTS,
                [
                    VectorPoint(
                        point_id("photo", p.id),
                        v,
                        {"space_id": space_id, "photo_id": p.id, "base": _dot(v, base_vec)},
                    )
                    for (p, _), v in zip(thumbs, vecs, strict=True)
                ],
            )
            now = utcnow()
            for p, _ in thumbs:
                p.content_indexed_at = now
            done += len(thumbs)
        await db.commit()
    return done


async def _clear_captions(db: AsyncSession, vectors: VectorStore, space_id: int) -> list[int]:
    """동의를 끄면 외부 분석 결과(장면 설명)와 그 벡터를 지운다."""
    photos = list(
        (
            await db.execute(select(Photo).where(Photo.space_id == space_id, Photo.captioned_at.is_not(None)))
        ).scalars()
    )
    if not photos:
        return []
    for p in photos:
        p.caption, p.captioned_at = None, None
    await db.commit()
    await vectors.delete_by(PHOTO_CAPTIONS, space_id)
    return [p.id for p in photos]


async def _caption(
    db: AsyncSession,
    storage: ObjectStorage,
    llm: LLMRegistry,
    vectors: VectorStore,
    space_id: int,
) -> list[int]:
    todo = list(
        (
            await db.execute(
                select(Photo)
                .where(
                    Photo.space_id == space_id,
                    Photo.captioned_at.is_(None),
                    Photo.thumb_key.is_not(None),
                )
                .order_by(Photo.id)
            )
        ).scalars()
    )
    changed: list[int] = []
    for p in todo:
        thumb = await _thumb(storage, str(p.thumb_key))
        if thumb is None:
            p.captioned_at = utcnow()
            continue
        try:
            res = await llm.describe_image(thumb, THUMB_MIME, CAPTION_INSTRUCTION, space_id=space_id)
            caption = clean_caption(res.content)
        except LLMContentFilteredError:
            caption = None  # 설명을 거부한 사진은 설명 없이 둔다 (다시 보내지 않음)
        except LLMError as exc:
            # 제공자 장애 — 여기서 멈추고 다음 실행에서 이어서 처리
            log.warning("photo.caption_failed", space_id=space_id, photo_id=p.id, error=type(exc).__name__)
            break
        p.caption, p.captioned_at = caption, utcnow()
        if caption:
            vec = (await llm.embed([caption]))[0]
            await vectors.upsert(
                PHOTO_CAPTIONS,
                [VectorPoint(point_id("caption", p.id), vec, {"space_id": space_id, "photo_id": p.id})],
            )
            changed.append(p.id)
        await db.commit()
    return changed


async def _reindex_events(
    db: AsyncSession, llm: LLMRegistry, vectors: VectorStore, space_id: int, photo_ids: list[int]
) -> None:
    if not photo_ids:
        return
    event_ids = set(
        (
            await db.execute(
                select(EventPhoto.event_id)
                .join(MemoryEvent, MemoryEvent.id == EventPhoto.event_id)
                .where(MemoryEvent.space_id == space_id, EventPhoto.photo_id.in_(photo_ids))
            )
        ).scalars()
    )
    for eid in sorted(event_ids):
        ev = await db.get(MemoryEvent, eid)
        if ev is None:
            continue
        captions = list(
            (
                await db.execute(
                    select(Photo.caption)
                    .join(EventPhoto, EventPhoto.photo_id == Photo.id)
                    .where(EventPhoto.event_id == eid, Photo.caption.is_not(None))
                    .order_by(Photo.taken_at)
                )
            ).scalars()
        )
        place = await db.get(Place, ev.place_id) if ev.place_id else None
        await index_event(llm, vectors, ev, place_label(place), [c for c in captions if c])


async def index_photo_contents(
    db: AsyncSession,
    storage: ObjectStorage,
    llm: LLMRegistry,
    vectors: VectorStore,
    encoder: ImageTextEncoder | None,
    space_id: int,
) -> dict[str, int]:
    space = await db.get(MemorySpace, space_id)
    if space is None or space.status == "deleting":
        return {"indexed": 0, "captioned": 0}
    indexed = await _index_clip(db, storage, vectors, encoder, space_id) if encoder else 0
    if space.photo_caption_opt_in:
        changed = await _caption(db, storage, llm, vectors, space_id)
    else:
        changed = await _clear_captions(db, vectors, space_id)
    try:
        await _reindex_events(db, llm, vectors, space_id, changed)
    except LLMError as exc:
        log.warning("photo.event_reindex_failed", space_id=space_id, error=type(exc).__name__)
    log.info("photo.contents_indexed", space_id=space_id, indexed=indexed, caption_changed=len(changed))
    return {"indexed": indexed, "captioned": len(changed)}
