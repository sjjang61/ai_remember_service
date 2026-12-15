"""시스템 프롬프트 빌더 (CLAUDE.md 9.2). 템플릿 버전(PROMPT_VERSION)은 모든 턴에 저장된다."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from app.ingest.pii import mask_pii
from app.llm.base import ChatMessage
from app.services.chat.reply_shape import ReplyPlan

PROMPT_VERSION = "persona-v2"
_ENV = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "prompts"),
    undefined=StrictUndefined,
    autoescape=False,
    trim_blocks=False,
    keep_trailing_newline=True,
)


@dataclass
class EventContext:
    id: int
    date: str
    title: str
    place: str | None = None
    summary: str | None = None
    companions: list[str] = field(default_factory=list)
    photo_notes: list[str] = field(default_factory=list)  # (Opt-in) 사진 장면 설명


@dataclass
class PromptContext:
    deceased_name: str
    relation: str
    user_nickname: str
    how_called: str
    profile: dict[str, Any]
    stats: dict[str, Any]
    examples: list[dict[str, str]]
    events: list[EventContext]
    chunks: list[str]
    life_updates: list[str] = field(default_factory=list)
    summaries: list[str] = field(default_factory=list)
    forbidden_topics: list[str] = field(default_factory=list)
    mode: str = "free"
    recall_event: EventContext | None = None
    reply_plan: ReplyPlan | None = None


PROFILE_KEYS = (
    "speech_style",
    "personality",
    "how_calls_user",
    "self_reference",
    "laugh_style",
    "emoji",
    "catchphrases",
    "affection_expression",
    "notes",
)
STATS_KEYS = ("avg_chars", "burst_avg")


def build_system_prompt(ctx: PromptContext) -> str:
    tmpl = _ENV.get_template("persona_system.jinja2")
    # 분석 결과/사용자 교정에 일부 항목이 없어도 렌더링이 실패하지 않도록 키를 채운다
    profile = {k: ctx.profile.get(k) for k in PROFILE_KEYS}
    stats = {k: ctx.stats.get(k) for k in STATS_KEYS}
    text = tmpl.render(
        deceased_name=ctx.deceased_name,
        relation=ctx.relation,
        user_nickname=ctx.user_nickname,
        how_called=ctx.how_called,
        profile=profile,
        stats=stats,
        examples=ctx.examples,
        events=ctx.events,
        chunks=ctx.chunks,
        life_updates=ctx.life_updates,
        summaries=ctx.summaries,
        forbidden_topics=ctx.forbidden_topics,
        mode=ctx.mode,
        recall_event=ctx.recall_event,
        reply_plan=ctx.reply_plan,
    )
    # LLM 전송 최소화: PII 재마스킹 (CLAUDE.md 13)
    return mask_pii(text)


def build_messages(
    system_prompt: str, history: list[tuple[str, str]], user_message: str | None
) -> list[ChatMessage]:
    """history: [(role, content)] — role은 user/persona. 최근 N턴만 전달된다."""
    msgs = [ChatMessage("system", system_prompt)]
    for role, content in history:
        msgs.append(ChatMessage("assistant" if role == "persona" else "user", mask_pii(content)))
    if user_message is not None:
        msgs.append(ChatMessage("user", mask_pii(user_message)))
    return msgs
