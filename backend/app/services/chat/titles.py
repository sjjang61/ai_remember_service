"""지난 대화 목록의 요약 제목 (CLAUDE.md 9.4). Worker에서 실행, 멱등 — 반영한 마지막 턴이 같으면 다시 만들지 않는다."""

from __future__ import annotations

import json
import re

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.models import ChatSession, ChatTurn, MemoryEvent, MemorySpace
from app.ingest.pii import mask_pii
from app.llm.base import ChatMessage, GenerationConfig, LLMError, LLMTask
from app.llm.registry import LLMRegistry
from app.services.safety.crisis import rule_assess

log = get_logger(__name__)

MAX_TITLE_CHARS = 30
MAX_TURNS = 40
# 이 사용자 메시지 수에 도달한 답장 직후 제목을 (다시) 만든다. 종료 시에도 한 번 더.
TITLE_AT_USER_TURNS = (1, 4)
FAREWELL_TITLE = "작별 인사"

_PROMPT = """다음은 사용자와, 떠나간 가족의 말투를 재현한 AI가 나눈 대화입니다.
사용자가 나중에 지난 대화 목록에서 이 대화를 알아볼 수 있도록 짧은 제목을 붙이세요.

- 15자 안팎의 담백한 명사구로 (예: "첫 출근 이야기", "제주 바다 추억", "김장하던 겨울 이야기")
- 사용자가 꺼낸 주제·근황·추억을 중심으로, 감정을 과장하거나 꾸미지 말 것
- 사람 이름·연락처 등 개인정보, 따옴표, 이모지는 넣지 말 것
반드시 {"title": "..."} 형식의 JSON 하나만 출력하세요."""


def default_title(sess: ChatSession, event: MemoryEvent | None) -> str | None:
    """LLM 제목이 생기기 전의 기본 제목."""
    if sess.mode == "farewell":
        return FAREWELL_TITLE
    if sess.mode == "recall" and event is not None:
        return event.title[:MAX_TITLE_CHARS]
    return None


def clean_title(raw: str) -> str | None:
    text = raw.strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            text = str(data.get("title") or "")
    except json.JSONDecodeError:
        pass
    text = re.sub(r"\s+", " ", text).strip().strip("\"'“”‘’「」").strip()
    if not text:
        return None
    text = mask_pii(text)[:MAX_TITLE_CHARS]
    # 위기 표현이 담긴 제목은 목록에 노출하지 않는다 (CLAUDE.md 2.4)
    if rule_assess(text).level != "none":
        return None
    return text


def _title_material(turns: list[ChatTurn]) -> list[ChatTurn]:
    """위기 신호가 감지된 사용자 턴과 그 직후 답장은 제목 재료에서 뺀다."""
    out: list[ChatTurn] = []
    skip_next_persona = False
    for t in turns:
        if t.role == "user":
            flagged = bool(t.safety_flag and t.safety_flag.startswith("crisis"))
            skip_next_persona = flagged
            if not flagged:
                out.append(t)
        elif t.role == "persona":
            if not skip_next_persona:
                out.append(t)
            skip_next_persona = False
    return out


async def user_turn_count(db: AsyncSession, session_id: int) -> int:
    return int(
        (
            await db.execute(
                select(func.count())
                .select_from(ChatTurn)
                .where(ChatTurn.session_id == session_id, ChatTurn.role == "user")
            )
        ).scalar_one()
    )


async def generate_title(db: AsyncSession, llm: LLMRegistry, session_id: int) -> str | None:
    sess = await db.get(ChatSession, session_id)
    if sess is None:
        return None
    space = await db.get(MemorySpace, sess.space_id)
    if space is None or space.status == "deleting":
        return None
    turns = list(
        (
            await db.execute(
                select(ChatTurn)
                .where(ChatTurn.session_id == sess.id, ChatTurn.role.in_(("user", "persona")))
                .order_by(ChatTurn.id)
            )
        ).scalars()
    )
    if not turns or turns[-1].id == sess.title_turn_id:
        return sess.title  # 새 대화가 없으면 다시 만들지 않는다
    material = _title_material(turns)
    if not any(t.role == "user" for t in material):
        return sess.title
    name = space.deceased_nickname or space.deceased_name
    transcript = "\n".join(
        f"{'사용자' if t.role == 'user' else name}: {mask_pii(t.content[:200])}" for t in material[:MAX_TURNS]
    )
    try:
        res = await llm.chat(
            LLMTask.MEMORY_SUMMARY,
            [ChatMessage("system", _PROMPT), ChatMessage("user", transcript)],
            space_id=space.id,
            config=GenerationConfig(temperature=0.3, max_tokens=60, response_format="json"),
        )
    except LLMError as exc:
        log.warning("chat.title_failed", session_id=sess.id, error=type(exc).__name__)
        return sess.title
    title = clean_title(res.content)
    sess.title_turn_id = turns[-1].id
    if title:
        sess.title = title
    await db.commit()
    log.info("chat.title_updated", session_id=sess.id, titled=bool(title))
    return sess.title
