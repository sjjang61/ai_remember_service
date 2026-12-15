"""건강한 이용 (CLAUDE.md 2.5): 일일 소프트 리밋, 휴식 권유, 과다 이용 시 상담 연계 안내, 레이트리밋."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.timeutil import utc_to_local
from app.db.base import utcnow
from app.db.models import ChatSession, ChatTurn, UsageDaily, User

MAX_GAP_COUNTED = timedelta(minutes=5)  # 턴 사이 간격은 최대 5분까지만 이용시간으로 인정
COUNSELING_WINDOW_DAYS = 14
COUNSELING_OVER_DAYS = 7

BREAK_MESSAGE = (
    "오늘 이야기를 꽤 오래 나누셨어요. 잠시 쉬면서 물 한 잔, 가벼운 산책은 어떠세요? 내일 또 이야기해요."
)


class RateLimitedError(AppError):
    status_code = 429
    code = "RATE_LIMITED"


@dataclass(frozen=True)
class UsageStatus:
    date: date
    chat_minutes: float
    turn_count: int
    limit: int
    over_limit: bool
    suggest_counseling: bool


def local_today(now: datetime | None = None) -> date:
    return utc_to_local(now or utcnow()).date()


async def _row(db: AsyncSession, user_id: int, d: date) -> UsageDaily:
    row = (
        await db.execute(select(UsageDaily).where(UsageDaily.user_id == user_id, UsageDaily.date == d))
    ).scalar_one_or_none()
    if row is None:
        row = UsageDaily(user_id=user_id, date=d, chat_minutes=0.0, turn_count=0)
        db.add(row)
        await db.flush()
    return row


async def record_activity(
    db: AsyncSession, user: User, session: ChatSession, now: datetime | None = None
) -> None:
    now = now or utcnow()
    row = await _row(db, user.id, local_today(now))
    if session.last_activity_at is not None:
        gap = min(now - session.last_activity_at, MAX_GAP_COUNTED)
        row.chat_minutes += max(gap.total_seconds(), 0) / 60
    else:
        row.chat_minutes += 0.5  # 세션 첫 메시지
    row.turn_count += 1
    session.last_activity_at = now


async def status(db: AsyncSession, user: User, now: datetime | None = None) -> UsageStatus:
    today = local_today(now)
    row = (
        await db.execute(select(UsageDaily).where(UsageDaily.user_id == user.id, UsageDaily.date == today))
    ).scalar_one_or_none()
    minutes = row.chat_minutes if row else 0.0
    over_days = (
        await db.execute(
            select(func.count())
            .select_from(UsageDaily)
            .where(
                UsageDaily.user_id == user.id,
                UsageDaily.date > today - timedelta(days=COUNSELING_WINDOW_DAYS),
                UsageDaily.chat_minutes > user.daily_limit_minutes,
            )
        )
    ).scalar() or 0
    return UsageStatus(
        date=today,
        chat_minutes=round(minutes, 1),
        turn_count=row.turn_count if row else 0,
        limit=user.daily_limit_minutes,
        over_limit=minutes >= user.daily_limit_minutes,
        suggest_counseling=over_days >= COUNSELING_OVER_DAYS,
    )


async def enforce_rate_limit(db: AsyncSession, user_id: int, now: datetime | None = None) -> None:
    now = now or utcnow()
    count = (
        await db.execute(
            select(func.count())
            .select_from(ChatTurn)
            .join(ChatSession, ChatSession.id == ChatTurn.session_id)
            .where(
                ChatSession.user_id == user_id,
                ChatTurn.role == "user",
                ChatTurn.created_at >= now - timedelta(minutes=1),
            )
        )
    ).scalar() or 0
    if count >= get_settings().chat_rate_limit_per_minute:
        raise RateLimitedError("메시지를 너무 빠르게 보내고 있어요. 잠시 후 다시 시도해 주세요.")


async def notice_already_sent(
    db: AsyncSession, session_id: int, flag: str, since: datetime | None = None
) -> bool:
    q = (
        select(func.count())
        .select_from(ChatTurn)
        .where(ChatTurn.session_id == session_id, ChatTurn.safety_flag == flag)
    )
    if since is not None:
        q = q.where(ChatTurn.created_at >= since)
    return bool((await db.execute(q)).scalar())
