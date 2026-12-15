"""홈 "오늘의 기억 카드" (CLAUDE.md 12 공간 홈).

사진 추억 이벤트와 그분이 실제로 남긴 대화 한 줄을 섞어 보여 준다.
- 오늘과 같은 시기(월·일 기준 ±7일, ±30일)의 기록을 먼저 고른다.
- 같은 날에는 같은 카드가 나오도록 (공간, 날짜) 시드로 고정된 순서로 섞는다.
- 지어낸 문장 없이 기록 원문만 인용한다 (CLAUDE.md 2.6-1). 마스킹된 PII가 들어간 문장은 고르지 않는다.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.timeutil import utc_to_local
from app.db.base import utcnow
from app.db.models import ConversationThread, MemoryEvent, Message, Photo
from app.schemas.memory import EventMessageRead, ThreadRead, TodayCardRead
from app.storage.s3 import ObjectStorage

MAX_THREADS_SCANNED = 60  # 대화 카드 후보로 메시지를 복호화해 볼 세션 수 상한
QUOTE_MIN, QUOTE_MAX = 8, 80
_WARM = (
    "사랑",
    "힘내",
    "보고 싶",
    "보고싶",
    "고마",
    "조심",
    "밥",
    "건강",
    "잘 자",
    "잘자",
    "응원",
    "걱정",
    "괜찮",
    "최고",
)


@dataclass
class _Candidate:
    kind: str
    id: int
    when: datetime  # UTC
    tier: int  # 0: 오늘 ±7일, 1: ±30일, 2: 그 밖
    shuffle: str


def _season_tier(when_utc: datetime, today: date) -> int:
    local = utc_to_local(when_utc).date()
    try:
        same_day = local.replace(year=today.year)
    except ValueError:  # 2월 29일
        same_day = date(today.year, 2, 28)
    diff = abs((same_day - today).days)
    diff = min(diff, 365 - diff)
    return 0 if diff <= 7 else 1 if diff <= 30 else 2


def _seed(space_id: int, today: date, kind: str, ident: int) -> str:
    return hashlib.sha256(f"{space_id}:{today.isoformat()}:{kind}:{ident}".encode()).hexdigest()


def _quote_score(text: str) -> int | None:
    t = text.strip()
    if not (QUOTE_MIN <= len(t) <= QUOTE_MAX) or "[" in t or "http" in t:
        return None
    score = 2 if any(w in t for w in _WARM) else 0
    return score + (1 if 12 <= len(t) <= 50 else 0)


def _pick(cands: list[_Candidate], limit: int) -> list[_Candidate]:
    ranked = sorted(cands, key=lambda c: (c.tier, c.shuffle))
    out: list[_Candidate] = []
    # 두 종류가 모두 있으면 각각 하나씩은 보여 준다
    for kind in ("photo", "chat"):
        first = next((c for c in ranked if c.kind == kind), None)
        if first and len(out) < limit:
            out.append(first)
    out += [c for c in ranked if c not in out][: max(0, limit - len(out))]
    return sorted(out, key=lambda c: (c.tier, c.shuffle))


async def today_cards(
    db: AsyncSession, storage: ObjectStorage, space_id: int, limit: int = 3, today: date | None = None
) -> list[TodayCardRead]:
    today = today or utc_to_local(utcnow()).date()
    events = list(
        (
            await db.execute(
                select(MemoryEvent).where(
                    MemoryEvent.space_id == space_id, MemoryEvent.cover_photo_id.is_not(None)
                )
            )
        ).scalars()
    )
    cands = [
        _Candidate("photo", e.id, e.start_at, _season_tier(e.start_at, today), _seed(space_id, today, "photo", e.id))
        for e in events
    ]  # fmt: skip

    threads = list(
        (
            await db.execute(select(ConversationThread).where(ConversationThread.space_id == space_id))
        ).scalars()
    )
    thread_rank = sorted(
        threads, key=lambda t: (_season_tier(t.started_at, today), _seed(space_id, today, "thread", t.id))
    )[:MAX_THREADS_SCANNED]
    quotes: dict[int, Message] = {}
    if thread_rank:
        msgs = (
            await db.execute(
                select(Message).where(
                    Message.space_id == space_id,
                    Message.thread_id.in_([t.id for t in thread_rank]),
                    Message.speaker_role == "deceased",
                    Message.content_type == "text",
                )
            )
        ).scalars()
        best: dict[int, tuple[int, str, Message]] = {}
        for m in msgs:
            score = _quote_score(m.content)
            if score is None or m.thread_id is None:
                continue
            key = (score, _seed(space_id, today, "msg", m.id))
            cur = best.get(m.thread_id)
            if cur is None or key > (cur[0], cur[1]):
                best[m.thread_id] = (score, key[1], m)
        quotes = {tid: v[2] for tid, v in best.items()}
    cands += [
        _Candidate("chat", m.id, m.sent_at, _season_tier(m.sent_at, today), _seed(space_id, today, "chat", m.id))
        for m in quotes.values()
    ]  # fmt: skip

    by_event = {e.id: e for e in events}
    by_msg = {m.id: m for m in quotes.values()}
    out: list[TodayCardRead] = []
    for c in _pick(cands, limit):
        if c.kind == "photo":
            ev = by_event[c.id]
            cover = await db.get(Photo, ev.cover_photo_id) if ev.cover_photo_id else None
            thumb = await storage.presign_get(cover.thumb_key) if cover and cover.thumb_key else None
            out.append(
                TodayCardRead(
                    kind="photo",
                    title=ev.title,
                    date=ev.start_at,
                    event_id=ev.id,
                    thread_id=None,
                    thumb_url=thumb,
                    on_this_day=c.tier == 0,
                )  # fmt: skip
            )
        else:
            m = by_msg[c.id]
            out.append(
                TodayCardRead(
                    kind="chat",
                    title=m.content.strip(),
                    date=m.sent_at,
                    event_id=None,
                    thread_id=m.thread_id,
                    thumb_url=None,
                    on_this_day=c.tier == 0,
                )  # fmt: skip
            )
    return out


async def thread_detail(db: AsyncSession, space_id: int, thread_id: int) -> ThreadRead:
    th = await db.get(ConversationThread, thread_id)
    if th is None or th.space_id != space_id:
        raise NotFoundError("대화를 찾을 수 없습니다.", code="THREAD_NOT_FOUND")
    msgs = (
        await db.execute(
            select(Message)
            .where(Message.space_id == space_id, Message.thread_id == th.id)
            .order_by(Message.sent_at, Message.id)
            .limit(300)
        )
    ).scalars()
    return ThreadRead(
        id=th.id,
        started_at=th.started_at,
        ended_at=th.ended_at,
        messages=[
            EventMessageRead(
                speaker_role=m.speaker_role, sent_at=m.sent_at, content=m.content, content_type=m.content_type
            )
            for m in msgs
        ],
    )
