"""추억 타임라인/지도/상세 조회 및 교정 (F-09, F-12)."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.db.models import (
    EventCompanion,
    EventPhoto,
    EventThread,
    MemoryEvent,
    Message,
    Person,
    Photo,
    Place,
)
from app.llm.registry import LLMRegistry
from app.schemas.memory import (
    CompanionRead,
    EventMessageRead,
    MapPin,
    MemoryEventDetail,
    MemoryEventRead,
    MemoryEventUpdate,
    PersonRead,
    PersonUpsert,
    PhotoRead,
    PlaceRead,
)
from app.services.memory.events import index_event, place_label
from app.storage.s3 import ObjectStorage
from app.vector.store import VectorStore


def _place_read(place: Place | None, override: str | None) -> PlaceRead | None:
    if place is None and not override:
        return None
    if place is None:
        return PlaceRead(id=0, label=override or "", address=None, place_name=override, region_1depth=None,
                         region_2depth=None, country=None)  # fmt: skip
    label = place_label(place) or ""
    if override:
        label = " ".join(p for p in (place.region_1depth, place.region_2depth, override) if p)
    return PlaceRead(
        id=place.id, label=label, address=place.address, place_name=override or place.place_name,
        region_1depth=place.region_1depth, region_2depth=place.region_2depth, country=place.country,
    )  # fmt: skip


async def _event_read(db: AsyncSession, storage: ObjectStorage, ev: MemoryEvent) -> MemoryEventRead:
    place = await db.get(Place, ev.place_id) if ev.place_id else None
    count = (
        await db.execute(select(func.count()).select_from(EventPhoto).where(EventPhoto.event_id == ev.id))
    ).scalar() or 0
    cover_url = None
    if ev.cover_photo_id:
        cover = await db.get(Photo, ev.cover_photo_id)
        if cover and cover.thumb_key:
            cover_url = await storage.presign_get(cover.thumb_key)
    return MemoryEventRead(
        id=ev.id, title=ev.title, summary=ev.summary, start_at=ev.start_at, end_at=ev.end_at,
        event_type=ev.event_type, place=_place_read(place, ev.place_name_override),
        center_lat=ev.center_lat, center_lng=ev.center_lng, photo_count=count,
        cover_thumb_url=cover_url, is_user_edited=ev.is_user_edited,
    )  # fmt: skip


async def list_events(
    db: AsyncSession,
    storage: ObjectStorage,
    space_id: int,
    date_from: date | None,
    date_to: date | None,
    place: str | None,
) -> list[MemoryEventRead]:
    q = select(MemoryEvent).where(MemoryEvent.space_id == space_id)
    # 날짜 필터는 현지(KST) 날짜 기준
    if date_from:
        q = q.where(
            MemoryEvent.end_at >= datetime.combine(date_from, datetime.min.time()) - timedelta(hours=9)
        )
    if date_to:
        q = q.where(
            MemoryEvent.start_at <= datetime.combine(date_to, datetime.max.time()) - timedelta(hours=9)
        )
    events = list((await db.execute(q.order_by(MemoryEvent.start_at))).scalars())
    out = [await _event_read(db, storage, e) for e in events]
    if place:
        needle = place.strip()
        out = [e for e in out if e.place and needle in (e.place.label + (e.place.address or ""))]
    return out


async def map_pins(db: AsyncSession, space_id: int) -> list[MapPin]:
    events = (
        await db.execute(
            select(MemoryEvent).where(MemoryEvent.space_id == space_id, MemoryEvent.center_lat.is_not(None))
        )
    ).scalars()
    return [
        MapPin(
            event_id=e.id,
            lat=e.center_lat,
            lng=e.center_lng,
            title=e.title,
            start_at=e.start_at,
            event_type=e.event_type,
        )  # fmt: skip
        for e in events
    ]


async def get_event(db: AsyncSession, space_id: int, event_id: int) -> MemoryEvent:
    ev = await db.get(MemoryEvent, event_id)
    if ev is None or ev.space_id != space_id:
        raise NotFoundError("추억을 찾을 수 없습니다.", code="EVENT_NOT_FOUND")
    return ev


async def event_detail(
    db: AsyncSession, storage: ObjectStorage, space_id: int, event_id: int
) -> MemoryEventDetail:
    ev = await get_event(db, space_id, event_id)
    base = await _event_read(db, storage, ev)
    photos = list(
        (
            await db.execute(
                select(Photo).join(EventPhoto, EventPhoto.photo_id == Photo.id)
                .where(EventPhoto.event_id == ev.id).order_by(Photo.taken_at)
            )
        ).scalars()
    )  # fmt: skip
    photo_reads = [
        PhotoRead(
            id=p.id,
            thumb_url=await storage.presign_get(p.thumb_key) if p.thumb_key else None,
            url=await storage.presign_get(p.storage_key),
            taken_at=p.taken_at,
            date_confidence=p.date_confidence,
            lat=p.lat,
            lng=p.lng,
        )  # fmt: skip
        for p in photos
    ]
    comps = (
        await db.execute(
            select(Person, EventCompanion.source, EventCompanion.confidence)
            .join(EventCompanion, EventCompanion.person_id == Person.id)
            .where(EventCompanion.event_id == ev.id)
        )
    ).all()
    msgs = (
        await db.execute(
            select(Message)
            .join(EventThread, EventThread.thread_id == Message.thread_id)
            .where(EventThread.event_id == ev.id, Message.space_id == space_id)
            .order_by(Message.sent_at)
            .limit(300)
        )
    ).scalars()
    return MemoryEventDetail(
        **base.model_dump(),
        photos=photo_reads,
        companions=[
            CompanionRead(id=p.id, display_name=p.display_name, relation=p.relation, source=s, confidence=c)
            for p, s, c in comps
        ],
        messages=[
            EventMessageRead(
                speaker_role=m.speaker_role, sent_at=m.sent_at, content=m.content, content_type=m.content_type
            )
            for m in msgs
        ],
    )


async def update_event(
    db: AsyncSession,
    llm: LLMRegistry,
    vectors: VectorStore,
    space_id: int,
    event_id: int,
    body: MemoryEventUpdate,
) -> None:
    ev = await get_event(db, space_id, event_id)
    data = body.model_dump(exclude_unset=True)
    for k in ("title", "summary", "event_type"):
        if k in data and data[k] is not None:
            setattr(ev, k, data[k])
    if "place_name" in data:
        ev.place_name_override = (data["place_name"] or "").strip() or None
    if body.companion_person_ids is not None:
        valid = set(
            (
                await db.execute(
                    select(Person.id).where(
                        Person.space_id == space_id, Person.id.in_(body.companion_person_ids)
                    )
                )
            ).scalars()
        )
        if valid != set(body.companion_person_ids):
            raise AppError("알 수 없는 인물이 포함되어 있습니다.", code="PERSON_NOT_FOUND")
        await db.execute(
            delete(EventCompanion).where(EventCompanion.event_id == ev.id, EventCompanion.source == "manual")
        )
        db.add_all(
            EventCompanion(event_id=ev.id, person_id=pid, source="manual", confidence=1.0) for pid in valid
        )
    ev.is_user_edited = True
    await db.commit()
    place = await db.get(Place, ev.place_id) if ev.place_id else None
    label = ev.place_name_override or place_label(place)
    await index_event(llm, vectors, ev, label)


async def list_persons(db: AsyncSession, space_id: int) -> list[PersonRead]:
    rows = (await db.execute(select(Person).where(Person.space_id == space_id).order_by(Person.id))).scalars()
    return [PersonRead(id=p.id, display_name=p.display_name, relation=p.relation) for p in rows]


async def replace_persons(db: AsyncSession, space_id: int, persons: list[PersonUpsert]) -> list[PersonRead]:
    existing = {
        p.id: p for p in (await db.execute(select(Person).where(Person.space_id == space_id))).scalars()
    }
    keep: set[int] = set()
    for item in persons:
        if item.id is not None:
            p = existing.get(item.id)
            if p is None:
                raise AppError("알 수 없는 인물입니다.", code="PERSON_NOT_FOUND")
            p.display_name, p.relation = item.display_name, item.relation
            keep.add(p.id)
        else:
            db.add(Person(space_id=space_id, display_name=item.display_name, relation=item.relation))
    removed = [pid for pid in existing if pid not in keep]
    if removed:
        await db.execute(delete(EventCompanion).where(EventCompanion.person_id.in_(removed)))
        await db.execute(delete(Person).where(Person.id.in_(removed)))
    await db.commit()
    return await list_persons(db, space_id)
