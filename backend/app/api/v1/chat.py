from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Response
from fastapi.responses import PlainTextResponse, StreamingResponse
from sqlalchemy import select

from app.core.deps import DB, LLM, CurrentUser, Vectors
from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.db.models import ChatTurn, User
from app.db.session import get_sessionmaker
from app.schemas.chat import (
    ChatMessageCreate,
    ChatSessionCreate,
    ChatSessionRead,
    ChatTurnRead,
    FeedbackCreate,
    RefPhoto,
)
from app.services.access import get_space_for
from app.services.chat import orchestrator as svc

router = APIRouter(tags=["chat"])
log = get_logger(__name__)


def _turn(t: ChatTurn) -> ChatTurnRead:
    return ChatTurnRead(
        id=t.id, role=t.role, content=t.content, is_ai_generated=t.is_ai_generated,
        ref_event_ids=list(t.ref_event_ids_json or []),
        ref_photos=[RefPhoto(**r) for r in (t.ref_photos_json or [])],
        safety_flag=t.safety_flag, feedback=t.feedback,
        created_at=t.created_at,
    )  # fmt: skip


@router.post("/spaces/{space_id}/chat/sessions", response_model=ChatSessionRead, status_code=201)
async def create_session(
    space_id: int, body: ChatSessionCreate, user: CurrentUser, db: DB, llm: LLM, vectors: Vectors
) -> ChatSessionRead:
    # 대화는 공간의 유족 구성원(owner/editor)만 — viewer는 열람만
    space, _ = await get_space_for(db, user.id, space_id, "editor", allow_archived=False)
    sess, opening = await svc.create_session(db, llm, vectors, user, space, body.mode, body.event_id)
    return ChatSessionRead(
        id=sess.id, space_id=space.id, mode=sess.mode, event_id=sess.event_id, started_at=sess.started_at,
        ended_at=sess.ended_at, ai_notice=svc.ai_notice(space), opening_turn=_turn(opening) if opening else None,
        title=sess.title, turn_count=1 if opening else 0, last_activity_at=sess.started_at,
    )  # fmt: skip


@router.get("/spaces/{space_id}/chat/sessions", response_model=list[ChatSessionRead])
async def list_sessions(space_id: int, user: CurrentUser, db: DB) -> list[ChatSessionRead]:
    space, _ = await get_space_for(db, user.id, space_id)
    return [
        ChatSessionRead(
            id=s.id,
            space_id=s.space_id,
            mode=s.mode,
            event_id=s.event_id,
            started_at=s.started_at,
            ended_at=s.ended_at,
            ai_notice=svc.ai_notice(space),
            title=s.title,
            turn_count=n,
            last_activity_at=s.last_activity_at or s.started_at,
        )  # fmt: skip
        for s, n in await svc.list_sessions(db, space_id, user.id)
    ]


def _sse(event: str, data: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/chat/sessions/{session_id}/messages")
async def send_message(
    session_id: int, body: ChatMessageCreate, user: CurrentUser, db: DB, llm: LLM, vectors: Vectors
) -> StreamingResponse:
    """SSE 스트리밍 응답. 사전 검증(권한/보관 상태/레이트리밋)은 HTTP 에러로 즉시 반환."""
    await svc.prepare_message(db, user, session_id, body.content)
    user_id = user.id

    async def gen() -> AsyncIterator[str]:
        # 스트리밍 동안 쓸 독립 세션 (요청 스코프 세션은 응답 시작 시 닫힐 수 있음)
        async with get_sessionmaker()() as sdb:
            u = await sdb.get(User, user_id)
            assert u is not None
            sess, space = await svc.load_session(sdb, session_id, user_id)
            try:
                async for ev in svc.stream_reply(sdb, llm, vectors, u, sess, space, body.content):
                    yield _sse(ev.event, ev.data)
            except Exception as exc:
                log.exception("chat.stream_failed", session_id=session_id, error=type(exc).__name__)
                yield _sse(
                    "error", {"code": "INTERNAL", "message": "문제가 생겼어요. 잠시 후 다시 시도해 주세요."}
                )

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/chat/sessions/{session_id}/messages", response_model=list[ChatTurnRead])
async def history(session_id: int, user: CurrentUser, db: DB) -> list[ChatTurnRead]:
    sess, _ = await svc.load_session(db, session_id, user.id)
    turns = (
        await db.execute(select(ChatTurn).where(ChatTurn.session_id == sess.id).order_by(ChatTurn.id))
    ).scalars()
    return [_turn(t) for t in turns]


@router.post("/chat/sessions/{session_id}/end", status_code=204)
async def end(session_id: int, user: CurrentUser, db: DB, llm: LLM) -> Response:
    sess, space = await svc.load_session(db, session_id, user.id)
    await svc.end_session(db, llm, sess, space)
    return Response(status_code=204)


@router.get("/chat/sessions/{session_id}/export", response_class=PlainTextResponse)
async def export(session_id: int, user: CurrentUser, db: DB) -> PlainTextResponse:
    sess, space = await svc.load_session(db, session_id, user.id)
    text = await svc.export_session(db, sess, space, user)
    return PlainTextResponse(
        text, headers={"Content-Disposition": f'attachment; filename="conversation-{session_id}.txt"'}
    )


@router.post("/chat/turns/{turn_id}/feedback", status_code=204)
async def feedback(turn_id: int, body: FeedbackCreate, user: CurrentUser, db: DB) -> Response:
    turn = await db.get(ChatTurn, turn_id)
    if turn is None or turn.role != "persona":
        raise NotFoundError("메시지를 찾을 수 없습니다.", code="TURN_NOT_FOUND")
    await svc.load_session(db, turn.session_id, user.id)
    turn.feedback = body.value
    await db.commit()
    return Response(status_code=204)
