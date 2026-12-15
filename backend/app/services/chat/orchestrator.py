"""페르소나 대화 오케스트레이션 (CLAUDE.md 9.1).

[1] Safety Pre-check → [2] 이용시간/레이트리밋 → [3] 컨텍스트 → [4] 프롬프트 → [5] LLM 스트리밍
→ [6] Safety Post-check(StreamGuard) → [7] 저장 + SSE 전송

SSE 이벤트: token, replace, refs, safety, notice, done, error (CLAUDE.md 11)
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, NotFoundError
from app.core.logging import get_logger
from app.db.base import utcnow
from app.db.models import (
    ChatSession,
    ChatSessionSummary,
    ChatTurn,
    CrisisEvent,
    MemoryEvent,
    MemorySpace,
    User,
    UserLifeUpdate,
)
from app.llm.base import ChatMessage, GenerationConfig, LLMError, LLMTask
from app.llm.registry import LLMRegistry
from app.services.chat.context import gather
from app.services.chat.life_updates import detect_life_update
from app.services.chat.photo_refs import select_refs
from app.services.chat.prompt_builder import PROMPT_VERSION, build_messages, build_system_prompt
from app.services.chat.titles import TITLE_AT_USER_TURNS, default_title, user_turn_count
from app.services.safety import usage
from app.services.safety.crisis import CRISIS_MESSAGE, CRISIS_RESOURCES, GRIEF_COUNSELING_NOTICE, assess
from app.services.safety.output_filter import StreamGuard, check_output
from app.vector.store import VectorStore
from app.vision.encoder import get_image_encoder
from app.workers.dispatch import enqueue

log = get_logger(__name__)

LOW_RISK_GUIDANCE = (
    "\n\n[지금 사용자의 상태]\n사용자가 많이 힘들어 보입니다. 말투는 유지하되 따뜻하게 지지하고, "
    "곁에 있는 사람들과 이야기하거나 전문가의 도움을 받는 것도 괜찮다고 부드럽게 권하세요."
)


def ai_notice(space: MemorySpace) -> str:
    return f"이 대화는 {space.deceased_nickname or space.deceased_name}님의 기록을 바탕으로 AI가 재구성한 것입니다."


@dataclass
class SSEEvent:
    event: str
    data: dict[str, Any]


async def load_session(db: AsyncSession, session_id: int, user_id: int) -> tuple[ChatSession, MemorySpace]:
    """대화는 세션을 만든 유족 사용자 본인만 접근 가능 (CLAUDE.md 1.4)."""
    sess = await db.get(ChatSession, session_id)
    if sess is None or sess.user_id != user_id:
        raise NotFoundError("대화를 찾을 수 없습니다.", code="SESSION_NOT_FOUND")
    space = await db.get(MemorySpace, sess.space_id)
    if space is None or space.deleted_at is not None or space.status == "deleting":
        raise NotFoundError("대화를 찾을 수 없습니다.", code="SESSION_NOT_FOUND")
    return sess, space


def _assert_writable(sess: ChatSession, space: MemorySpace) -> None:
    if space.status == "archived":
        raise ForbiddenError("추모 보관된 공간에서는 새 대화를 할 수 없습니다.", code="SPACE_ARCHIVED")
    if sess.ended_at is not None:
        raise ForbiddenError("종료된 대화입니다. 새 대화를 시작해 주세요.", code="SESSION_ENDED")


async def prepare_message(
    db: AsyncSession, user: User, session_id: int, content: str
) -> tuple[ChatSession, MemorySpace]:
    """스트리밍 시작 전 검증 (HTTP 에러로 응답 가능한 단계)."""
    sess, space = await load_session(db, session_id, user.id)
    _assert_writable(sess, space)
    await usage.enforce_rate_limit(db, user.id)
    return sess, space


async def stream_reply(
    db: AsyncSession,
    llm: LLMRegistry,
    vectors: VectorStore,
    user: User,
    sess: ChatSession,
    space: MemorySpace,
    content: str,
) -> AsyncIterator[SSEEvent]:
    # 사용자 턴 저장
    user_turn = ChatTurn(session_id=sess.id, role="user", content=content, is_ai_generated=False)
    db.add(user_turn)
    await usage.record_activity(db, user, sess)
    await db.commit()

    # [1] Safety Pre-check — 항상 LLM 응답 생성 전에 실행
    risk = await assess(content, llm)
    if risk.level != "none":
        db.add(
            CrisisEvent(
                user_id=user.id, space_id=space.id, turn_id=user_turn.id, level=risk.level,
                detector=risk.detector, score=risk.score,
            )
        )  # fmt: skip
        user_turn.safety_flag = f"crisis_{risk.level}"
        await db.commit()
        log.warning("safety.crisis_detected", turn_id=user_turn.id, level=risk.level, detector=risk.detector)
    if risk.is_crisis:
        sys_turn = ChatTurn(
            session_id=sess.id, role="system", content=CRISIS_MESSAGE, is_ai_generated=False,
            safety_flag=f"crisis_{risk.level}", prompt_version=PROMPT_VERSION,
        )  # fmt: skip
        db.add(sys_turn)
        await db.commit()
        yield SSEEvent(
            "safety", {"level": risk.level, "message": CRISIS_MESSAGE, "resources": CRISIS_RESOURCES}
        )
        yield SSEEvent("done", {"turn_id": sys_turn.id, "usage": {"in": 0, "out": 0}})
        return
    # low: 대화는 계속하되(crisis_events에는 기록됨) 프롬프트에 지지 지침을 추가한다. `safety` SSE 이벤트는
    # medium 이상에서만 보낸다 — 클라이언트는 safety 이벤트를 받으면 페르소나 응답을 위기 카드로 대체한다.

    # [2] 이용시간
    st = await usage.status(db, user)
    notices: list[SSEEvent] = []
    if st.over_limit and not await usage.notice_already_sent(db, sess.id, "break_notice"):
        db.add(
            ChatTurn(
                session_id=sess.id, role="system", content=usage.BREAK_MESSAGE, safety_flag="break_notice"
            )
        )
        notices.append(SSEEvent("notice", {"kind": "break_suggestion", "message": usage.BREAK_MESSAGE}))
    if st.suggest_counseling and not await usage.notice_already_sent(db, sess.id, "counseling_notice"):
        db.add(
            ChatTurn(
                session_id=sess.id,
                role="system",
                content=GRIEF_COUNSELING_NOTICE,
                safety_flag="counseling_notice",
            )
        )
        notices.append(SSEEvent("notice", {"kind": "counseling", "message": GRIEF_COUNSELING_NOTICE}))
    await db.commit()

    # [3] 컨텍스트 · [4] 프롬프트
    ctx = await gather(db, llm, vectors, space, user, sess, content, exclude_turn_id=user_turn.id)
    system_prompt = build_system_prompt(ctx.prompt) + (LOW_RISK_GUIDANCE if risk.level == "low" else "")
    messages = build_messages(system_prompt, ctx.history, content)

    # [5] 생성 · [6] Post-check
    guard = StreamGuard(list(space.forbidden_topics or []))
    try:
        provider, stream = await llm.stream(
            LLMTask.PERSONA_CHAT, messages, space_id=space.id, space_provider=space.llm_provider_override
        )
        if sess.llm_provider and sess.llm_provider != provider.name:
            log.warning(
                "chat.provider_changed", session_id=sess.id, prev=sess.llm_provider, now=provider.name
            )
        async for tok in stream:
            out = guard.feed(tok)
            if out:
                yield SSEEvent("token", {"text": out})
            if guard.violation:
                break
        tail = guard.flush()
        if tail:
            yield SSEEvent("token", {"text": tail})
    except LLMError as exc:
        log.error("chat.llm_failed", session_id=sess.id, error=type(exc).__name__)
        yield SSEEvent(
            "error",
            {
                "code": "LLM_UNAVAILABLE",
                "message": "지금은 답장을 만들 수 없어요. 잠시 후 다시 시도해 주세요.",
            },
        )
        return

    final_text = guard.buffer.strip()
    flag: str | None = None
    if guard.violation:
        final_text = guard.violation.replacement
        flag = f"output_filtered:{guard.violation.rule}"
        log.warning("safety.output_filtered", session_id=sess.id, rule=guard.violation.rule)
        yield SSEEvent("replace", {"text": final_text})
    if not final_text:
        final_text = "…"

    # [7] 참조 확정 — 답장이 실제로 맞닿은 추억·사진만 (관계없는 사진을 붙이지 않는다)
    refs = await select_refs(db, llm, vectors, get_image_encoder(), space.id, ctx.refs, content, final_text)

    # 저장
    u = provider.last_stream_usage
    sess.llm_provider = provider.name
    sess.llm_model = u.model or None
    turn = ChatTurn(
        session_id=sess.id, role="persona", content=final_text, is_ai_generated=True,
        prompt_version=PROMPT_VERSION, llm_provider=provider.name, input_tokens=u.input_tokens,
        output_tokens=u.output_tokens, ref_event_ids_json=refs.event_ids, ref_photos_json=refs.photos,
        safety_flag=flag,
    )  # fmt: skip
    db.add(turn)
    if upd := detect_life_update(content):
        db.add(UserLifeUpdate(space_id=space.id, user_id=user.id, content=upd, mentioned_at=utcnow()))
    await db.commit()
    if await user_turn_count(db, sess.id) in TITLE_AT_USER_TURNS:
        enqueue("title_chat_session", session_id=sess.id)  # 지난 대화 목록의 요약 제목 (Worker)

    if refs.event_ids or refs.photos:
        yield SSEEvent("refs", {"event_ids": refs.event_ids, "photos": refs.photos})
    for n in notices:
        yield n
    yield SSEEvent("done", {"turn_id": turn.id, "usage": {"in": u.input_tokens, "out": u.output_tokens}})


BACKFILL_TITLES_PER_LIST = 10


async def list_sessions(db: AsyncSession, space_id: int, user_id: int) -> list[tuple[ChatSession, int]]:
    """내 대화 목록 (최근 활동 순) + 메시지 수. 제목이 아직 없는 지난 대화는 제목 생성을 맡긴다 (도입 전 대화용)."""
    counts = (
        select(ChatTurn.session_id, func.count().label("n"))
        .where(ChatTurn.role.in_(("user", "persona")))
        .group_by(ChatTurn.session_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(ChatSession, func.coalesce(counts.c.n, 0))
            .outerjoin(counts, counts.c.session_id == ChatSession.id)
            .where(ChatSession.space_id == space_id, ChatSession.user_id == user_id)
            .order_by(
                func.coalesce(ChatSession.last_activity_at, ChatSession.started_at).desc(),
                ChatSession.id.desc(),
            )
        )
    ).all()
    out = [(sess, int(n)) for sess, n in rows]
    pending = [s for s, n in out if n > 0 and s.title_turn_id is None]
    for sess in pending[:BACKFILL_TITLES_PER_LIST]:
        enqueue("title_chat_session", session_id=sess.id)
    return out


async def create_session(
    db: AsyncSession,
    llm: LLMRegistry,
    vectors: VectorStore,
    user: User,
    space: MemorySpace,
    mode: str,
    event_id: int | None,
) -> tuple[ChatSession, ChatTurn | None]:
    if space.status == "archived":
        raise ForbiddenError("추모 보관된 공간에서는 새 대화를 할 수 없습니다.", code="SPACE_ARCHIVED")
    event: MemoryEvent | None = None
    if mode == "recall":
        if event_id is None:
            raise NotFoundError("추억을 선택해 주세요.", code="EVENT_REQUIRED")
        event = await db.get(MemoryEvent, event_id)
        if event is None or event.space_id != space.id:
            raise NotFoundError("추억을 찾을 수 없습니다.", code="EVENT_NOT_FOUND")
    sess = ChatSession(
        space_id=space.id,
        user_id=user.id,
        mode=mode,
        event_id=event.id if event else None,
        started_at=utcnow(),
    )
    sess.title = default_title(sess, event)
    db.add(sess)
    await db.commit()
    opening = await generate_opening(db, llm, vectors, user, sess, space) if mode == "recall" else None
    return sess, opening


async def generate_opening(
    db: AsyncSession,
    llm: LLMRegistry,
    vectors: VectorStore,
    user: User,
    sess: ChatSession,
    space: MemorySpace,
) -> ChatTurn | None:
    """회상 모드: 고인이 먼저 말을 거는 오프닝 (CLAUDE.md 9.3). 사실은 기록 기반일 때만."""
    ev = await db.get(MemoryEvent, sess.event_id) if sess.event_id else None
    if ev is None:
        return None
    ctx = await gather(db, llm, vectors, space, user, sess, f"{ev.title} {ev.summary or ''}")
    instruction = (
        "(사용자가 방금 [지금 함께 떠올리는 추억] 카드를 열었습니다. 평소 말투로 그 추억을 먼저 짧게 꺼내며 말을 걸어 주세요. "
        "기록에 있는 사실만 언급하고, 1~2문장으로.)"
    )
    messages = [ChatMessage("system", build_system_prompt(ctx.prompt)), ChatMessage("user", instruction)]
    try:
        res = await llm.chat(
            LLMTask.PERSONA_CHAT, messages, space_id=space.id, space_provider=space.llm_provider_override,
            config=GenerationConfig(temperature=0.7, max_tokens=200),
        )  # fmt: skip
    except LLMError as exc:
        log.warning("chat.opening_failed", session_id=sess.id, error=type(exc).__name__)
        return None
    check = check_output(res.content, list(space.forbidden_topics or []))
    text = res.content.strip() if check.ok else check.replacement
    turn = ChatTurn(
        session_id=sess.id, role="persona", content=text, is_ai_generated=True, prompt_version=PROMPT_VERSION,
        llm_provider=res.provider, input_tokens=res.input_tokens, output_tokens=res.output_tokens,
        ref_event_ids_json=[ev.id],
        # 회상 오프닝은 그 추억 자체가 주제 — 대표 사진을 함께 보여준다
        ref_photos_json=[{"photo_id": ev.cover_photo_id, "event_id": ev.id}] if ev.cover_photo_id else [],
        safety_flag=None if check.ok else f"output_filtered:{check.rule}",
    )  # fmt: skip
    sess.llm_provider, sess.llm_model = res.provider, res.model
    db.add(turn)
    await db.commit()
    return turn


_SUMMARY_PROMPT = """다음은 사용자와 AI(고인의 말투를 재현) 사이의 대화입니다. 다음 대화에서 이어서 기억할 수 있도록
사용자가 이야기한 근황·감정·중요한 이야기를 3문장 이내로 요약하세요. 사실만 요약하고 해석을 덧붙이지 마세요."""


async def end_session(db: AsyncSession, llm: LLMRegistry, sess: ChatSession, space: MemorySpace) -> None:
    """세션 종료 시 요약을 chat_session_summaries에 저장 (CLAUDE.md 9.4)."""
    if sess.ended_at is not None:
        return
    sess.ended_at = utcnow()
    turns = list(
        (
            await db.execute(
                select(ChatTurn)
                .where(ChatTurn.session_id == sess.id, ChatTurn.role.in_(("user", "persona")))
                .order_by(ChatTurn.id)
            )
        ).scalars()
    )
    if len(turns) >= 4:
        transcript = "\n".join(
            f"{'사용자' if t.role == 'user' else 'AI'}: {t.content[:300]}" for t in turns[-60:]
        )
        try:
            res = await llm.chat(
                LLMTask.MEMORY_SUMMARY,
                [ChatMessage("system", _SUMMARY_PROMPT), ChatMessage("user", transcript)],
                space_id=space.id, space_provider=space.llm_provider_override,
                config=GenerationConfig(temperature=0.2, max_tokens=300, response_format="text"),
            )  # fmt: skip
            if res.content.strip():
                db.add(
                    ChatSessionSummary(
                        session_id=sess.id,
                        summary=res.content.strip()[:2000],
                        covers_until_turn_id=turns[-1].id,
                    )
                )
        except LLMError as exc:
            log.warning("chat.summary_failed", session_id=sess.id, error=type(exc).__name__)
    await db.commit()
    if turns:
        enqueue("title_chat_session", session_id=sess.id)  # 마친 대화 전체를 반영해 제목을 다듬는다


EXPORT_WATERMARK = "※ 이 기록의 '{name}' 메시지는 생전 대화 기록을 바탕으로 AI가 재구성한 것이며, 실제 {name}님이 작성한 글이 아닙니다."


async def export_session(db: AsyncSession, sess: ChatSession, space: MemorySpace, user: User) -> str:
    """대화 내보내기 — 워터마크 문구 포함 (CLAUDE.md 2.1)."""
    name = space.deceased_nickname or space.deceased_name
    turns = list(
        (
            await db.execute(select(ChatTurn).where(ChatTurn.session_id == sess.id).order_by(ChatTurn.id))
        ).scalars()
    )
    lines = [EXPORT_WATERMARK.format(name=name), f"대화 시작: {sess.started_at:%Y-%m-%d %H:%M} (UTC)", ""]
    for t in turns:
        if t.role == "user":
            who = user.nickname
        elif t.role == "persona":
            who = f"{name} (AI 재구성)"
        else:
            who = "안내"
        lines.append(f"[{t.created_at:%Y-%m-%d %H:%M}] {who}: {t.content}")
    lines += ["", EXPORT_WATERMARK.format(name=name)]
    return "\n".join(lines)
