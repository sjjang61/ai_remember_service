from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.deps import DB, LLM, CurrentUser, Storage, Vectors
from app.schemas.memory import (
    MapPin,
    MemoryEventDetail,
    MemoryEventRead,
    MemoryEventUpdate,
    PersonRead,
    PersonsUpdate,
    ThreadRead,
    TodayCardRead,
)
from app.services.access import get_space_for
from app.services.memory import timeline as svc
from app.services.memory import today as today_svc

router = APIRouter(prefix="/spaces/{space_id}", tags=["memories"])


@router.get("/memories", response_model=list[MemoryEventRead])
async def list_memories(
    space_id: int,
    user: CurrentUser,
    db: DB,
    storage: Storage,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    place: str | None = None,
) -> list[MemoryEventRead]:
    await get_space_for(db, user.id, space_id)
    return await svc.list_events(db, storage, space_id, date_from, date_to, place)


@router.get("/memories/map", response_model=list[MapPin])
async def memories_map(space_id: int, user: CurrentUser, db: DB) -> list[MapPin]:
    await get_space_for(db, user.id, space_id)
    return await svc.map_pins(db, space_id)


@router.get("/memories/today", response_model=list[TodayCardRead])
async def memories_today(
    space_id: int,
    user: CurrentUser,
    db: DB,
    storage: Storage,
    limit: Annotated[int, Query(ge=1, le=10)] = 3,
) -> list[TodayCardRead]:
    await get_space_for(db, user.id, space_id)
    return await today_svc.today_cards(db, storage, space_id, limit)


@router.get("/threads/{thread_id}", response_model=ThreadRead)
async def thread_detail(space_id: int, thread_id: int, user: CurrentUser, db: DB) -> ThreadRead:
    await get_space_for(db, user.id, space_id)
    return await today_svc.thread_detail(db, space_id, thread_id)


@router.get("/memories/{event_id}", response_model=MemoryEventDetail)
async def memory_detail(
    space_id: int, event_id: int, user: CurrentUser, db: DB, storage: Storage
) -> MemoryEventDetail:
    await get_space_for(db, user.id, space_id)
    return await svc.event_detail(db, storage, space_id, event_id)


@router.patch("/memories/{event_id}", response_model=MemoryEventDetail)
async def update_memory(
    space_id: int, event_id: int, body: MemoryEventUpdate, user: CurrentUser, db: DB, storage: Storage,
    llm: LLM, vectors: Vectors,
) -> MemoryEventDetail:  # fmt: skip
    await get_space_for(db, user.id, space_id, "editor", allow_archived=False)
    await svc.update_event(db, llm, vectors, space_id, event_id, body)
    return await svc.event_detail(db, storage, space_id, event_id)


@router.get("/persons", response_model=list[PersonRead])
async def list_persons(space_id: int, user: CurrentUser, db: DB) -> list[PersonRead]:
    await get_space_for(db, user.id, space_id)
    return await svc.list_persons(db, space_id)


@router.put("/persons", response_model=list[PersonRead])
async def put_persons(space_id: int, body: PersonsUpdate, user: CurrentUser, db: DB) -> list[PersonRead]:
    await get_space_for(db, user.id, space_id, "editor", allow_archived=False)
    return await svc.replace_persons(db, space_id, body.persons)
