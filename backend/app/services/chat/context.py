"""대화 컨텍스트 수집 (CLAUDE.md 9.1-[3]): 페르소나·few-shot·RAG(chat_chunks, memory_events)·이력·근황."""

from __future__ import annotations

import random
import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.timeutil import utc_to_local
from app.db.models import (
    ChatSession,
    ChatSessionSummary,
    ChatTurn,
    EventCompanion,
    MemoryEvent,
    MemorySpace,
    Person,
    PersonaExample,
    PersonaProfile,
    Place,
    User,
    UserLifeUpdate,
)
from app.llm.base import LLMError
from app.llm.registry import LLMRegistry
from app.services.chat.photo_refs import RefCandidates, photo_notes, search_photos
from app.services.chat.prompt_builder import EventContext, PromptContext
from app.services.chat.reply_shape import plan_reply
from app.services.chat_ingest import thread_chunks
from app.services.memory.events import place_label
from app.services.persona.analyzer import effective_profile
from app.services.persona.stats import situation_tag
from app.vector.store import CHAT_CHUNKS, MEMORY_EVENTS, VectorStore
from app.vision.encoder import get_image_encoder

log = get_logger(__name__)

HISTORY_TURNS = 20
MAX_EXAMPLES = 10
TOP_K_CHUNKS = 4
TOP_K_EVENTS = 3
MIN_SCORE = 0.25  # 컨텍스트 후보 기준 (참조 확정은 EVENT_REF_MIN_SCORE 로 다시 검사)


@dataclass
class GatheredContext:
    prompt: PromptContext
    history: list[tuple[str, str]]
    refs: RefCandidates


async def event_contexts(db: AsyncSession, events: list[MemoryEvent]) -> list[EventContext]:
    out: list[EventContext] = []
    notes = await photo_notes(db, [ev.id for ev in events])
    for ev in events:
        place = await db.get(Place, ev.place_id) if ev.place_id else None
        comps = (
            await db.execute(
                select(Person.display_name)
                .join(EventCompanion, EventCompanion.person_id == Person.id)
                .where(EventCompanion.event_id == ev.id)
            )
        ).scalars()
        local = utc_to_local(ev.start_at)
        out.append(
            EventContext(
                ev.id,
                f"{local:%Y년 %m월 %d일}",
                ev.title,
                place_label(place),
                ev.summary,
                list(comps),
                notes.get(ev.id, []),
            )
        )
    return out


async def _keyword_events(db: AsyncSession, space_id: int, text: str) -> list[tuple[MemoryEvent, bool]]:
    """장소명·제목·연도 언급 매칭 (벡터 검색 보완). (이벤트, 장소를 직접 짚었는지) — 직접 짚은 것만 참조로 바로 확정한다."""
    events = list(
        (
            await db.execute(
                select(MemoryEvent)
                .where(MemoryEvent.space_id == space_id)
                .order_by(MemoryEvent.start_at)
                .limit(500)
            )
        ).scalars()
    )
    if not events:
        return []
    years = set(re.findall(r"(19\d{2}|20\d{2})년?", text))
    hits: list[tuple[MemoryEvent, bool]] = []
    place_cache: dict[int, Place | None] = {}
    for ev in events:
        if ev.place_id and ev.place_id not in place_cache:
            place_cache[ev.place_id] = await db.get(Place, ev.place_id)
        pl = place_cache.get(ev.place_id) if ev.place_id else None
        names = [n for n in (pl.place_name, pl.region_2depth, pl.region_1depth) if n] if pl else []
        tokens = {t for n in names for t in re.split(r"\s+", n) if len(t) >= 2}
        tokens |= {re.sub(r"(특별자치도|특별자치시|특별시|광역시|도|시|군|구)$", "", t) for t in tokens}
        tokens = {t for t in tokens if len(t) >= 2}
        title_tokens = {
            t for t in re.split(r"[\s,]+", ev.title) if len(t) >= 2 and not t.endswith(("년", "월", "일"))
        }
        if any(t in text for t in tokens):
            hits.append((ev, True))
        elif any(t in text for t in title_tokens) or (str(utc_to_local(ev.start_at).year) in years):
            # 제목 낱말("하루", "산책")·연도만 겹친 경우는 답장 후 관련도 검사를 거친다
            hits.append((ev, False))
    return hits[:TOP_K_EVENTS]


async def gather(
    db: AsyncSession,
    llm: LLMRegistry,
    vectors: VectorStore,
    space: MemorySpace,
    user: User,
    session: ChatSession,
    user_message: str,
    exclude_turn_id: int | None = None,
    rng: random.Random | None = None,
) -> GatheredContext:
    profile_row = (
        await db.execute(select(PersonaProfile).where(PersonaProfile.space_id == space.id))
    ).scalar_one_or_none()
    profile = effective_profile(profile_row)
    removed = (
        set((profile_row.user_edited_json or {}).get("removed_example_ids", [])) if profile_row else set()
    )

    # Few-shot: 현재 상황 태그와 같은 예시 우선 + 나머지로 다양성 확보
    tag = situation_tag(user_message)
    examples = [
        e for e in (await db.execute(select(PersonaExample).where(PersonaExample.space_id == space.id))).scalars()
        if e.id not in removed
    ]  # fmt: skip
    # 매 턴 순서를 섞어 일부만 골라 같은 답장이 반복되지 않게 한다 (CLAUDE.md 9.2)
    rng = rng or random.Random()
    rng.shuffle(examples)
    examples.sort(key=lambda e: e.situation_tag != tag)  # 안정 정렬: 같은 태그 우선, 그 안은 무작위
    picked: list[PersonaExample] = []
    tags_seen: dict[str, int] = {}
    for e in examples:
        if tags_seen.get(e.situation_tag, 0) >= (6 if e.situation_tag == tag else 2):
            continue
        tags_seen[e.situation_tag] = tags_seen.get(e.situation_tag, 0) + 1
        picked.append(e)
        if len(picked) >= MAX_EXAMPLES:
            break

    # RAG — 반드시 space_id 필터 (VectorStore가 강제)
    chunks: list[str] = []
    events: list[MemoryEvent] = []
    qvec: list[float] | None = None
    try:
        qvec = (await llm.embed([user_message]))[0]
        for hit in await vectors.search(CHAT_CHUNKS, space.id, qvec, TOP_K_CHUNKS):
            if hit.score < MIN_SCORE:
                continue
            th_chunks = await thread_chunks(db, int(hit.payload["thread_id"]))
            idx = int(hit.payload.get("chunk_index", 0))
            if idx < len(th_chunks):
                chunks.append(f"({hit.payload.get('date', '')})\n{th_chunks[idx]}")
        for hit in await vectors.search(MEMORY_EVENTS, space.id, qvec, TOP_K_EVENTS):
            if hit.score < MIN_SCORE:
                continue
            ev = await db.get(MemoryEvent, int(hit.payload["event_id"]))
            if ev and ev.space_id == space.id:
                events.append(ev)
    except LLMError as exc:
        log.warning("chat.rag_failed", session_id=session.id, error=type(exc).__name__)
    explicit: list[int] = []
    for ev, direct in await _keyword_events(db, space.id, user_message):
        if direct:
            explicit.append(ev.id)
        if ev.id not in {e.id for e in events}:
            events.append(ev)
    # 사진 내용 검색 (로컬 CLIP · Opt-in 장면 설명): 말한 내용이 담긴 사진의 추억을 앞에 둔다
    settings = get_settings()
    for photo_hit in (
        await search_photos(
            db, vectors, get_image_encoder(), space.id, [user_message], settings.photo_ref_min_score, qvec
        )
    )[:2]:
        if photo_hit.event_id not in {e.id for e in events}:
            pev = await db.get(MemoryEvent, photo_hit.event_id)
            if pev is not None and pev.space_id == space.id:
                events.insert(0, pev)
    recall_ctx = None
    if session.mode == "recall" and session.event_id:
        rev = await db.get(MemoryEvent, session.event_id)
        if rev and rev.space_id == space.id:
            recall_ctx = (await event_contexts(db, [rev]))[0]
            events = [e for e in events if e.id != rev.id]
    events = events[: TOP_K_EVENTS + 1]

    # 이력: 최근 20턴 원문 (현재 사용자 턴 제외, 시스템 안내 턴 제외)
    q = select(ChatTurn).where(ChatTurn.session_id == session.id, ChatTurn.role.in_(("user", "persona")))
    if exclude_turn_id is not None:
        q = q.where(ChatTurn.id != exclude_turn_id)
    recent = list((await db.execute(q.order_by(ChatTurn.id.desc()).limit(HISTORY_TURNS))).scalars())[::-1]
    history = [(t.role, t.content) for t in recent]

    summaries = list(
        (
            await db.execute(
                select(ChatSessionSummary.summary)
                .join(ChatSession, ChatSession.id == ChatSessionSummary.session_id)
                .where(ChatSession.space_id == space.id, ChatSession.user_id == user.id)
                .order_by(ChatSessionSummary.id.desc())
                .limit(3)
            )
        ).scalars()
    )[::-1]
    updates = list(
        (
            await db.execute(
                select(UserLifeUpdate.content)
                .where(UserLifeUpdate.space_id == space.id, UserLifeUpdate.user_id == user.id)
                .order_by(UserLifeUpdate.mentioned_at.desc())
                .limit(5)
            )
        ).scalars()
    )

    how_called = (
        space.how_deceased_called_user or ((profile.get("how_calls_user") or [None])[0]) or user.nickname
    )
    prompt = PromptContext(
        deceased_name=space.deceased_nickname or space.deceased_name,
        relation=space.relation,
        user_nickname=user.nickname,
        how_called=str(how_called),
        profile={k: v for k, v in profile.items() if not k.startswith("_")},
        stats=profile.get("_stats", {}) or {},
        examples=[{"context": e.context_text, "response": e.response_text} for e in picked],
        events=await event_contexts(db, events),
        chunks=chunks,
        life_updates=updates,
        summaries=summaries,
        forbidden_topics=list(space.forbidden_topics or []),
        mode=session.mode,
        recall_event=recall_ctx,
    )
    prompt.reply_plan = plan_reply(prompt.stats, user_message, session.mode, rng)
    refs = RefCandidates(
        event_ids=[e.id for e in events],
        explicit_event_ids=[i for i in explicit if i in {e.id for e in events}],
        recall_event_id=recall_ctx.id if recall_ctx else None,
    )
    return GatheredContext(prompt, history, refs)
