"""추억 이벤트 생성·연결·인덱싱 (CLAUDE.md 8.3-4,5 / 8.5). Worker에서 실행, 멱등.

- 사용자가 수정한 이벤트(is_user_edited)와 그 사진은 재클러스터링 대상에서 제외한다.
- 자동 이벤트는 cluster_key(소속 사진 id 해시)로 식별해, 같은 묶음이면 id/제목을 유지한다.
"""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.timeutil import utc_to_local
from app.db.models import (
    ConversationThread,
    EventCompanion,
    EventPhoto,
    EventThread,
    MemoryEvent,
    MemorySpace,
    Message,
    Photo,
    Place,
)
from app.ingest.photo.cluster import EventCluster, PhotoPoint, cluster_photos
from app.ingest.photo.geocode import PlaceInfo
from app.ingest.pii import mask_pii
from app.llm.base import ChatMessage, LLMError, LLMTask
from app.llm.registry import LLMRegistry
from app.vector.store import MEMORY_EVENTS, VectorPoint, VectorStore, point_id

log = get_logger(__name__)

MAX_PHOTO_NOTES = 5

_SUMMARY_PROMPT = """사진 묶음의 메타데이터와 (있다면) 그 무렵 실제로 나눈 대화 일부를 보고, 추억 이벤트의 제목과 한 줄 요약을 만드세요.
규칙:
- 제공된 정보(날짜, 장소, 사진 수, 대화)에 있는 사실만 사용하세요. 없는 사건·감정·인물을 지어내지 마세요.
- 제목은 20자 안팎, 따뜻하고 담백하게. 예: "제주 협재해변 산책"
- 요약은 1문장, 60자 이내.
JSON으로만 답하세요: {"title": "...", "summary": "..."}"""


def place_label(place: Place | None) -> str | None:
    if place is None:
        return None
    return PlaceInfo(
        place.lat_r, place.lng_r, place.address, place.place_name,
        place.region_1depth, place.region_2depth, place.country, place.source,
    ).label  # fmt: skip


def fallback_title(start_local: datetime, label: str | None, event_type: str) -> str:
    when = f"{start_local.year}년 {start_local.month}월"
    if label:
        return f"{when}, {label}" + (" 여행" if event_type == "trip" else "")
    return f"{when} {start_local.day}일의 기록"


def _local_point(p: Photo) -> PhotoPoint:
    assert p.taken_at is not None
    off = timedelta(minutes=p.tz_offset_minutes if p.tz_offset_minutes is not None else 540)
    return PhotoPoint(p.id, p.taken_at + off, p.lat, p.lng)


async def _threads_in_range(
    db: AsyncSession, space_id: int, start_utc: datetime, end_utc: datetime
) -> list[int]:
    rows = (
        await db.execute(
            select(ConversationThread.id).where(
                ConversationThread.space_id == space_id,
                ConversationThread.started_at <= end_utc,
                ConversationThread.ended_at >= start_utc,
            )
        )
    ).scalars()
    return list(rows)


def _day_bounds_utc(
    start_local: datetime, end_local: datetime, pad_days: int = 0
) -> tuple[datetime, datetime]:
    """이벤트의 현지 날짜 범위(± pad_days)를 UTC 경계로."""
    s = datetime.combine(start_local.date() - timedelta(days=pad_days), datetime.min.time())
    e = datetime.combine(end_local.date() + timedelta(days=pad_days), datetime.max.time())
    return s - timedelta(hours=9), e - timedelta(hours=9)


async def _conversation_excerpt(db: AsyncSession, thread_ids: list[int], limit_chars: int = 1500) -> str:
    if not thread_ids:
        return ""
    rows = (
        await db.execute(
            select(Message.speaker_role, Message.content)
            .where(Message.thread_id.in_(thread_ids), Message.content_type == "text")
            .order_by(Message.sent_at)
            .limit(60)
        )
    ).all()
    out, size = [], 0
    for role, content in rows:
        line = f"{'그 사람' if role == 'deceased' else '나'}: {mask_pii(content)[:150]}"
        if size + len(line) > limit_chars:
            break
        out.append(line)
        size += len(line)
    return "\n".join(out)


async def _summarize(
    llm: LLMRegistry, space: MemorySpace, ev: EventCluster, label: str | None, excerpt: str
) -> tuple[str, str | None]:
    title = fallback_title(ev.start, label, ev.event_type)
    info = {
        "기간": f"{ev.start:%Y-%m-%d}"
        + (f" ~ {ev.end:%Y-%m-%d}" if ev.end.date() != ev.start.date() else ""),
        "장소": label or "알 수 없음",
        "사진 수": len(ev.photo_ids),
        "유형": {"trip": "여행", "outing": "나들이", "daily": "일상"}.get(ev.event_type, ev.event_type),
        "함께한 사람(기록상)": space.deceased_nickname or space.deceased_name,
    }
    user = json.dumps(info, ensure_ascii=False) + ("\n\n[그 무렵 대화]\n" + excerpt if excerpt else "")
    try:
        res = await llm.chat(
            LLMTask.MEMORY_SUMMARY,
            [ChatMessage("system", _SUMMARY_PROMPT), ChatMessage("user", user)],
            space_id=space.id,
            space_provider=space.llm_provider_override,
        )
        t = res.content.strip()
        data = json.loads(t[t.find("{") : t.rfind("}") + 1])
        llm_title = str(data.get("title") or "").strip()[:200]
        summary = str(data.get("summary") or "").strip()[:1000] or None
        return (llm_title or title), summary
    except (LLMError, ValueError, TypeError) as exc:
        log.warning("memory.summary_failed", space_id=space.id, error=type(exc).__name__)
        return title, None


async def index_event(
    llm: LLMRegistry,
    vectors: VectorStore,
    ev: MemoryEvent,
    label: str | None,
    photo_notes: list[str] | None = None,
) -> None:
    local = utc_to_local(ev.start_at)
    text = f"{ev.title}. {ev.summary or ''} {local:%Y년 %m월 %d일} {label or ''}".strip()
    if photo_notes:  # (Opt-in) 사진 장면 설명 — 사진 내용으로도 이 추억을 찾을 수 있게
        text += " 사진: " + " / ".join(photo_notes[:MAX_PHOTO_NOTES])
    vec = (await llm.embed([text]))[0]
    await vectors.upsert(
        MEMORY_EVENTS,
        [VectorPoint(point_id("event", ev.id), vec, {"space_id": ev.space_id, "event_id": ev.id})],
    )


async def _delete_events(db: AsyncSession, vectors: VectorStore, space_id: int, ids: list[int]) -> None:
    if not ids:
        return
    for model in (EventPhoto, EventThread, EventCompanion):
        await db.execute(delete(model).where(model.event_id.in_(ids)))
    await db.execute(delete(MemoryEvent).where(MemoryEvent.id.in_(ids)))
    for i in ids:
        await vectors.delete_by(MEMORY_EVENTS, space_id, event_id=i)


async def rebuild_events(db: AsyncSession, llm: LLMRegistry, vectors: VectorStore, space_id: int) -> int:
    space = await db.get(MemorySpace, space_id)
    if space is None:
        return 0
    edited_ids = list(
        (
            await db.execute(
                select(MemoryEvent.id).where(
                    MemoryEvent.space_id == space_id, MemoryEvent.is_user_edited.is_(True)
                )
            )
        ).scalars()
    )
    locked_photo_ids = set(
        (await db.execute(select(EventPhoto.photo_id).where(EventPhoto.event_id.in_(edited_ids)))).scalars()
        if edited_ids
        else []
    )
    photos = [
        p
        for p in (
            await db.execute(select(Photo).where(Photo.space_id == space_id, Photo.taken_at.is_not(None)))
        ).scalars()
        if p.id not in locked_photo_ids
    ]
    by_id = {p.id: p for p in photos}
    clusters = await asyncio.to_thread(cluster_photos, [_local_point(p) for p in photos])

    existing = {
        e.cluster_key: e
        for e in (
            await db.execute(
                select(MemoryEvent).where(
                    MemoryEvent.space_id == space_id, MemoryEvent.is_user_edited.is_(False)
                )
            )
        ).scalars()
    }
    keep_keys = {c.cluster_key for c in clusters}
    await _delete_events(db, vectors, space_id, [e.id for k, e in existing.items() if k not in keep_keys])

    places = {pl.id: pl for pl in (await db.execute(select(Place))).scalars()} if photos else {}
    created = 0
    for c in clusters:
        members = [by_id[i] for i in c.photo_ids]
        place_counts = Counter(p.place_id for p in members if p.place_id)
        place = places.get(place_counts.most_common(1)[0][0]) if place_counts else None
        label = place_label(place)
        start_utc = min(p.taken_at for p in members if p.taken_at)
        end_utc = max(p.taken_at for p in members if p.taken_at)
        cover = next((p for p in members if p.date_confidence == "high"), members[0])

        ev = existing.get(c.cluster_key)
        s_utc, e_utc = _day_bounds_utc(c.start, c.end)
        thread_ids = await _threads_in_range(db, space_id, s_utc, e_utc)
        if ev is None:
            title, summary = await _summarize(
                llm, space, c, label, await _conversation_excerpt(db, thread_ids)
            )
            ev = MemoryEvent(space_id=space_id, title=title, summary=summary, cluster_key=c.cluster_key)
            db.add(ev)
            created += 1
        ev.start_at, ev.end_at = start_utc, end_utc
        ev.place_id = place.id if place else None
        ev.center_lat, ev.center_lng = c.center_lat, c.center_lng
        ev.event_type = c.event_type
        ev.cover_photo_id = cover.id
        await db.flush()

        await db.execute(delete(EventPhoto).where(EventPhoto.event_id == ev.id))
        await db.execute(delete(EventThread).where(EventThread.event_id == ev.id))
        db.add_all(EventPhoto(event_id=ev.id, photo_id=pid) for pid in c.photo_ids)
        db.add_all(EventThread(event_id=ev.id, thread_id=tid) for tid in thread_ids)
        await db.flush()
        await index_event(llm, vectors, ev, label, [p.caption for p in members if p.caption])
    await db.commit()
    log.info("memory.events_rebuilt", space_id=space_id, events=len(clusters), created=created)
    return len(clusters)


async def relink_threads(db: AsyncSession, space_id: int) -> None:
    """대화 인제스트 후 기존 이벤트에 같은 기간 대화 세션을 다시 연결."""
    events = list((await db.execute(select(MemoryEvent).where(MemoryEvent.space_id == space_id))).scalars())
    for ev in events:
        s_utc, e_utc = _day_bounds_utc(utc_to_local(ev.start_at), utc_to_local(ev.end_at))
        tids = await _threads_in_range(db, space_id, s_utc, e_utc)
        await db.execute(delete(EventThread).where(EventThread.event_id == ev.id))
        db.add_all(EventThread(event_id=ev.id, thread_id=t) for t in tids)
    await db.commit()
