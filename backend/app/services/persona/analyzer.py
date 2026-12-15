"""Persona Profile 생성/병합 (CLAUDE.md 8.2)."""

from __future__ import annotations

import asyncio
import json
import random
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.timeutil import utc_to_local
from app.db.base import utcnow
from app.db.models import MemorySpace, Message, PersonaExample, PersonaProfile
from app.ingest.pii import mask_pii
from app.llm.base import ChatMessage, LLMError, LLMTask
from app.llm.registry import LLMRegistry
from app.services.persona.stats import StyleMessage, compute_stats, select_examples

log = get_logger(__name__)

_STYLE_PROMPT = """다음은 한 사람(이하 '그 사람')이 가족/지인과 나눈 실제 메시지 일부입니다(개인정보는 마스킹됨).
그 사람의 말투와 성격을 분석해 아래 JSON 형식으로만 답하세요. 기록에서 근거를 찾을 수 없는 항목은 빈 값으로 두세요.
추측으로 사실(직업, 병력, 가족사 등)을 만들어내지 마세요.

{
  "personality": "성격 한두 문장",
  "speech_style": "말투 특징 한두 문장 (반말/존댓말, 어미, 문장 길이, 끊어 보내기 등)",
  "how_calls_user": ["상대를 부르는 호칭"],
  "self_reference": ["자기 자신을 지칭하는 말"],
  "catchphrases": ["자주 쓰는 말버릇/표현"],
  "laugh_style": "웃음 표현 습관 (예: ㅋㅋ 길게, ^^ 자주)",
  "emoji": ["자주 쓰는 이모지/이모티콘"],
  "interests": ["주요 관심사/화제"],
  "affection_expression": "애정·걱정을 표현하는 방식"
}"""

EDITABLE_KEYS = (
    "how_calls_user",
    "self_reference",
    "speech_style",
    "personality",
    "catchphrases",
    "emoji",
    "laugh_style",
    "interests",
    "affection_expression",
    "notes",
)


async def load_style_messages(db: AsyncSession, space_id: int) -> list[StyleMessage]:
    rows = (
        await db.execute(
            select(Message.speaker_role, Message.sent_at, Message.content, Message.content_type)
            .where(Message.space_id == space_id)
            .order_by(Message.sent_at)
        )
    ).all()
    # 시간대 통계는 현지 시각 기준
    return [StyleMessage(r[0], utc_to_local(r[1]), r[2], r[3]) for r in rows]


def _sample_for_llm(messages: list[StyleMessage], max_chars: int = 6000) -> str:
    """대표 대화 샘플: 무작위 구간 몇 개를 골라 '그 사람'/'상대' 라벨로 익명화."""
    text_msgs = [m for m in messages if m.content_type == "text"]
    if not text_msgs:
        return ""
    rnd = random.Random(42)  # 재현 가능
    out: list[str] = []
    size = 0
    starts = sorted(rnd.sample(range(len(text_msgs)), k=min(12, len(text_msgs))))
    for s in starts:
        for m in text_msgs[s : s + 12]:
            line = f"{'그 사람' if m.speaker_role == 'deceased' else '상대'}: {mask_pii(m.content)[:200]}"
            if size + len(line) > max_chars:
                return "\n".join(out)
            out.append(line)
            size += len(line)
        out.append("---")
    return "\n".join(out)


def _parse_json(text: str) -> dict[str, Any]:
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t.split("\n", 1)[1] if "\n" in t else t
    start, end = t.find("{"), t.rfind("}")
    if start < 0 or end < 0:
        return {}
    try:
        data = json.loads(t[start : end + 1])
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def profile_from_stats(stats: dict[str, Any]) -> dict[str, Any]:
    """LLM 요약 실패 시에도 사용할 수 있는 통계 기반 프로필."""
    laugh = stats.get("laugh", {})
    laugh_style = ""
    if laugh:
        best = max(laugh.items(), key=lambda kv: kv[1].get("per_message", 0))
        if best[1].get("per_message", 0) > 0.05:
            laugh_style = f"{best[0]} 자주 사용 (평균 {best[1].get('avg_length', 0)}글자)"
    banmal = stats.get("banmal_ratio", 0)
    return {
        "speech_style": f"{'반말' if banmal >= 0.5 else '존댓말'} {round(max(banmal, 1 - banmal) * 100)}%, "
        f"메시지 평균 {stats.get('avg_chars', 0)}자, 끊어 보내기 평균 {stats.get('burst_avg', 1)}개",
        "how_calls_user": stats.get("user_address_terms", [])[:3],
        "self_reference": stats.get("self_reference", []),
        "catchphrases": stats.get("frequent_expressions", [])[:8],
        "laugh_style": laugh_style,
        "emoji": stats.get("emoji_top", [])[:5],
        "interests": list(stats.get("topics", {}).keys())[:5],
    }


def effective_profile(profile: PersonaProfile | None) -> dict[str, Any]:
    """profile_json 위에 user_edited_json(사용자 교정)을 덮어쓴 최종 프로필."""
    if profile is None:
        return {}
    merged = dict(profile.profile_json or {})
    for k, v in (profile.user_edited_json or {}).items():
        if v not in (None, "", []):
            merged[k] = v
    merged["_stats"] = {
        k: profile.stats_json.get(k)
        for k in ("banmal_ratio", "avg_chars", "burst_avg", "ending_distribution", "emoji_top")
        if profile.stats_json
    }
    return merged


async def build_persona(db: AsyncSession, llm: LLMRegistry, space_id: int) -> PersonaProfile:
    """멱등: 같은 입력이면 같은 결과로 프로필/예시를 갱신 (예시는 전체 교체, 사용자 교정은 보존)."""
    space = await db.get(MemorySpace, space_id)
    assert space is not None
    messages = await load_style_messages(db, space_id)
    stats = await asyncio.to_thread(compute_stats, messages)
    profile_json = profile_from_stats(stats)

    sample = _sample_for_llm(messages)
    if sample:
        try:
            res = await llm.chat(
                LLMTask.STYLE_ANALYSIS,
                [ChatMessage("system", _STYLE_PROMPT), ChatMessage("user", sample)],
                space_id=space_id,
                space_provider=space.llm_provider_override,
            )
            llm_json = _parse_json(res.content)
            profile_json.update({k: v for k, v in llm_json.items() if k in EDITABLE_KEYS and v})
        except LLMError as exc:
            log.warning("persona.style_llm_failed", space_id=space_id, error=type(exc).__name__)

    examples = await asyncio.to_thread(select_examples, messages)

    profile = (
        await db.execute(select(PersonaProfile).where(PersonaProfile.space_id == space_id))
    ).scalar_one_or_none()
    if profile is None:
        profile = PersonaProfile(space_id=space_id, version=1)
        db.add(profile)
    else:
        profile.version += 1
    profile.stats_json = stats
    profile.profile_json = profile_json
    profile.analyzed_at = utcnow()

    await db.execute(delete(PersonaExample).where(PersonaExample.space_id == space_id))
    for ex in examples:
        db.add(
            PersonaExample(
                space_id=space_id,
                context_text=mask_pii(ex.context),
                response_text=mask_pii(ex.response),
                situation_tag=ex.tag,
            )
        )
    await db.commit()
    log.info("persona.built", space_id=space_id, version=profile.version, examples=len(examples))
    return profile
