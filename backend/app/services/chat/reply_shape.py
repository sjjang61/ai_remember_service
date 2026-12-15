"""답장 모양 결정 (CLAUDE.md 9.2) — 고인의 실제 분포에서 이번 턴의 메시지 개수·길이를 뽑는다.

LLM에 "평균 14자, 1.4개 정도"처럼 막연하게 주면 매번 긴 여러 줄 답장이 나오므로,
턴마다 구체적인 숫자(메시지 n개, 각 p50자 안팎)를 정해 프롬프트에 명시한다.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

LONG_USER_MESSAGE = 60  # 이 글자 수 이상이면 한 개 더 허용
MAX_BUBBLES = 4
DEFAULT_P50 = 15
DEFAULT_P90 = 30


@dataclass(frozen=True)
class ReplyPlan:
    bubbles: int
    chars_target: int
    chars_max: int


def _distribution(stats: dict[str, Any]) -> tuple[float, float, float]:
    dist = stats.get("burst_dist")
    if isinstance(dist, dict):
        try:
            w = (float(dist.get("1", 0)), float(dist.get("2", 0)), float(dist.get("3", 0)))
            if sum(w) > 0:
                return w
        except (TypeError, ValueError):
            pass
    # 예전 프로필(burst_dist 없음): burst_avg로 근사
    try:
        avg = float(stats.get("burst_avg") or 1.0)
    except (TypeError, ValueError):
        avg = 1.0
    p1 = min(1.0, max(0.2, 2.0 - avg))
    rest = 1.0 - p1
    return (p1, rest * 0.7, rest * 0.3)


def _int(value: Any, default: int) -> int:
    try:
        v = int(float(value))
    except (TypeError, ValueError):
        return default
    return v if v > 0 else default


def plan_reply(
    stats: dict[str, Any], user_message: str, mode: str = "free", rng: random.Random | None = None
) -> ReplyPlan:
    rng = rng or random.Random()
    w1, w2, w3 = _distribution(stats)
    bubbles = rng.choices((1, 2, 3), weights=(w1, w2, w3))[0]
    if len(user_message.strip()) >= LONG_USER_MESSAGE:
        bubbles += 1
    if mode == "farewell":
        bubbles += 1

    avg = _int(stats.get("avg_chars"), DEFAULT_P50)
    p50 = _int(stats.get("chars_p50"), avg)
    p90 = _int(stats.get("chars_p90"), max(p50 * 2, DEFAULT_P90))
    # 극단값 보정: 너무 짧으면 반응조차 못 하고, 너무 길면 설명조가 된다
    p50 = min(max(p50, 6), 60)
    p90 = min(max(p90, p50 + 5), 120)
    if mode == "farewell":
        p50, p90 = int(p50 * 1.5), int(p90 * 1.5)
    return ReplyPlan(bubbles=min(bubbles, MAX_BUBBLES), chars_target=p50, chars_max=p90)
