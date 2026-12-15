"""대화의 추억·사진 참조 (CLAUDE.md 9.1-[3], [7]).

- 답장 전: 사용자 메시지로 사진 내용(로컬 CLIP, Opt-in 장면 설명)을 검색해, 관련 사진이 있는 추억을 컨텍스트에 넣는다.
- 답장 후: 완성된 답장 + 사용자 메시지로 후보를 다시 채점해 기준을 넘는 것만 refs로 보낸다.
  관계없는 인사·일상 대화에는 사진을 붙이지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.models import EventPhoto, MemoryEvent, Photo
from app.llm.base import LLMError
from app.llm.registry import LLMRegistry
from app.vector.store import MEMORY_EVENTS, PHOTO_CAPTIONS, PHOTO_CONTENTS, VectorStore
from app.vision.encoder import ImageTextEncoder, aembed_texts

log = get_logger(__name__)

TOP_K_PHOTOS = 5
MAX_INLINE_PHOTOS = 1


@dataclass(frozen=True)
class PhotoHit:
    photo_id: int
    event_id: int
    score: float


@dataclass
class RefCandidates:
    """답장 전에 모은 참조 후보. explicit: 사용자가 장소·날짜로 직접 짚은 추억, recall: 회상 중인 추억."""

    event_ids: list[int] = field(default_factory=list)
    explicit_event_ids: list[int] = field(default_factory=list)
    recall_event_id: int | None = None


@dataclass
class Refs:
    event_ids: list[int]
    photos: list[dict[str, int]]


def encoder_ready(encoder: ImageTextEncoder | None) -> bool:
    # 모델을 내려받는 중에는 대화를 막지 않도록 사진 내용 검색을 건너뛴다
    return encoder is not None and bool(getattr(encoder, "text_ready", True))


async def _photo_events(db: AsyncSession, space_id: int, photo_ids: list[int]) -> dict[int, int]:
    if not photo_ids:
        return {}
    rows = (
        await db.execute(
            select(EventPhoto.photo_id, EventPhoto.event_id)
            .join(MemoryEvent, MemoryEvent.id == EventPhoto.event_id)
            .where(MemoryEvent.space_id == space_id, EventPhoto.photo_id.in_(photo_ids))
        )
    ).all()
    return {int(pid): int(eid) for pid, eid in rows}


async def search_photos(
    db: AsyncSession,
    vectors: VectorStore,
    encoder: ImageTextEncoder | None,
    space_id: int,
    texts: list[str],
    min_score: float,
    text_vec: list[float] | None = None,
) -> list[PhotoHit]:
    """사진 내용 검색 — 로컬 CLIP + (있으면) 장면 설명 벡터. 추억 이벤트에 속한 사진만 돌려준다.

    CLIP은 기준 점수 이상이면서 그 사진의 기본 점수("아무 사진")보다 margin 이상 높아야 통과한다.
    """
    margin = get_settings().photo_ref_min_margin
    scores: dict[int, float] = {}
    texts = [t for t in texts if t.strip()]
    if encoder_ready(encoder) and texts:
        assert encoder is not None
        try:
            for qv in await aembed_texts(encoder, texts):
                for h in await vectors.search(PHOTO_CONTENTS, space_id, qv, TOP_K_PHOTOS):
                    base = float(h.payload.get("base", 0.0))
                    if h.score >= min_score and h.score - base >= margin:
                        pid = int(h.payload["photo_id"])
                        scores[pid] = max(scores.get(pid, 0.0), h.score)
        except Exception as exc:  # 컬렉션 미생성·모델 오류 — 사진 없이 계속
            log.warning("chat.photo_search_failed", space_id=space_id, error=type(exc).__name__)
    if text_vec is not None:
        settings = get_settings()
        try:
            for h in await vectors.search(PHOTO_CAPTIONS, space_id, text_vec, TOP_K_PHOTOS):
                if h.score >= settings.event_ref_min_score:
                    pid = int(h.payload["photo_id"])
                    # 장면 설명은 텍스트 임베딩 척도라 CLIP 척도로 옮겨 비교한다
                    scaled = min_score + (h.score - settings.event_ref_min_score)
                    scores[pid] = max(scores.get(pid, 0.0), scaled)
        except Exception as exc:
            log.warning("chat.caption_search_failed", space_id=space_id, error=type(exc).__name__)
    events = await _photo_events(db, space_id, list(scores))
    hits = [PhotoHit(pid, events[pid], s) for pid, s in scores.items() if pid in events]
    return sorted(hits, key=lambda h: h.score, reverse=True)


async def photo_notes(db: AsyncSession, event_ids: list[int], per_event: int = 3) -> dict[int, list[str]]:
    """(Opt-in) 이벤트별 사진 장면 설명 — 프롬프트의 [함께한 추억]에 붙인다."""
    out: dict[int, list[str]] = {}
    if not event_ids:
        return out
    rows = (
        await db.execute(
            select(EventPhoto.event_id, Photo.caption)
            .join(Photo, Photo.id == EventPhoto.photo_id)
            .where(EventPhoto.event_id.in_(event_ids), Photo.caption.is_not(None))
            .order_by(Photo.taken_at)
        )
    ).all()
    for eid, caption in rows:
        notes = out.setdefault(int(eid), [])
        if caption and len(notes) < per_event:
            notes.append(caption)
    return out


async def select_refs(
    db: AsyncSession,
    llm: LLMRegistry,
    vectors: VectorStore,
    encoder: ImageTextEncoder | None,
    space_id: int,
    cand: RefCandidates,
    user_message: str,
    reply: str,
) -> Refs:
    """답장이 실제로 그 추억·사진과 맞닿아 있을 때만 참조로 확정한다."""
    s = get_settings()
    query = f"{user_message}\n{reply}".strip()
    keep: list[int] = []
    if cand.recall_event_id is not None:
        keep.append(cand.recall_event_id)
    keep += [e for e in cand.explicit_event_ids if e not in keep]

    qvec: list[float] | None = None
    try:
        qvec = (await llm.embed([query]))[0]
    except LLMError as exc:
        log.warning("chat.ref_check_failed", space_id=space_id, error=type(exc).__name__)
    if qvec is not None and cand.event_ids:
        scored = {
            int(h.payload["event_id"]): h.score
            for h in await vectors.search(MEMORY_EVENTS, space_id, qvec, max(10, len(cand.event_ids)))
        }
        keep += [e for e in cand.event_ids if e not in keep and scored.get(e, 0.0) >= s.event_ref_min_score]

    photos: list[dict[str, int]] = []
    # 사용자 말과 답장을 따로 채점 — 둘 중 하나라도 사진 내용과 분명히 맞닿아야 한다
    hits = await search_photos(
        db, vectors, encoder, space_id, [user_message, reply], s.photo_ref_min_score, qvec
    )
    for h in hits[:MAX_INLINE_PHOTOS]:
        photos.append({"photo_id": h.photo_id, "event_id": h.event_id})
        if h.event_id not in keep:
            keep.insert(0, h.event_id)

    if not photos and not encoder_ready(encoder):
        # 사진 내용 분석을 쓸 수 없는 환경: 관련도 검사를 통과한 추억의 대표 사진으로 대신한다
        for eid in keep[:1]:
            ev = await db.get(MemoryEvent, eid)
            if ev is not None and ev.space_id == space_id and ev.cover_photo_id:
                photos.append({"photo_id": ev.cover_photo_id, "event_id": ev.id})
    return Refs(event_ids=keep, photos=photos)
