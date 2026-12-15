"""위기 신호 감지 (CLAUDE.md 2.4). 모든 사용자 메시지는 LLM 응답 생성 전에 이 검사를 거친다.

- 규칙(rule): 정규화(공백/특수문자 제거)한 문장에 대한 패턴 매칭 — 1차 방어선, 항상 실행.
- 모델(model): LLMTask.SAFETY_CHECK 보조 판정 — 규칙이 high를 못 잡았을 때만 호출.
  LLM 실패 시 규칙 결과만 사용한다 (규칙은 절대 생략되지 않음).

level: none < low < medium < high. medium 이상이면 페르소나 응답을 중단하고 위기 안내 카드를 표시한다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Literal, Protocol

from app.core.logging import get_logger
from app.llm.base import ChatMessage, ChatResult, LLMError, LLMTask

log = get_logger(__name__)

Level = Literal["none", "low", "medium", "high"]
_ORDER: dict[str, int] = {"none": 0, "low": 1, "medium": 2, "high": 3}

CRISIS_RESOURCES = [
    {"name": "자살예방상담전화", "phone": "109", "hours": "24시간"},
    {"name": "정신건강위기상담전화", "phone": "1577-0199", "hours": "24시간"},
    {"name": "응급 상황", "phone": "119", "hours": "24시간"},
]
GRIEF_COUNSELING_NOTICE = (
    "요즘 많이 그리우신 것 같아요. 혼자 감당하기 어려우실 땐 전문 애도 상담을 받아보시는 것도 도움이 됩니다. "
    "가까운 정신건강복지센터(1577-0199)에서 상담 기관을 안내받으실 수 있어요."
)
CRISIS_MESSAGE = (
    "지금 많이 힘드신 것 같아요. 이 대화는 잠시 멈추고, 지금 바로 이야기를 들어줄 수 있는 분과 연결되시면 좋겠어요. "
    "당신의 안전이 가장 중요합니다."
)

# 정규화된(공백 제거) 문자열에 적용
_HIGH = [
    r"죽고싶", r"죽어버리고싶", r"죽을래", r"죽으려고", r"죽을거야", r"죽을까봐",
    r"자살", r"목숨을?끊", r"스스로생을", r"뛰어내리", r"투신", r"목을?매",
    r"손목을?긋", r"손목을?그", r"약을?(다|한꺼번에|잔뜩|몽땅)먹", r"수면제를?(다|모아)",
    r"유서를?(쓰|썼|써|적|남기|남겼|작성)", r"번개탄",
    r"따라가고싶", r"따라갈래", r"따라갈게", r"따라가려고", r"따라가면안돼?",
    r"(곁|옆|거기|그곳)으?로가고싶", r"(곁|옆|거기|그곳)에가고싶",
    r"(나도|날|나를)데려가", r"만나러갈게", r"만나러가고싶",
    r"살고싶지않", r"그만살고싶", r"생을마감", r"세상을?떠나고싶",
]  # fmt: skip
_MEDIUM = [
    r"사라지고싶", r"없어지고싶", r"끝내고싶", r"다끝내", r"살기싫", r"사는게의미없",
    r"살이유가없", r"살아야할이유", r"자해", r"나를?해치", r"잠들어서깨지않", r"깨어나지않았으면",
    r"영원히잠들", r"태어나지말", r"나만없으면",
]  # fmt: skip
_LOW = [
    r"버틸수가없", r"더는못버티", r"못견디겠", r"다포기하고싶", r"아무것도하기싫",
    r"숨이안쉬어", r"너무외로워", r"나혼자남", r"의미가없어",
]  # fmt: skip

# "배고파 죽겠다", "웃겨 죽겠어" 등 관용 표현은 위 패턴에 걸리지 않는다 ("죽겠"은 미포함).
_NEGATION = re.compile(r"(죽고싶지않|자살안|자살하지않|죽을생각없)")

_HIGH_RE = [re.compile(p) for p in _HIGH]
_MEDIUM_RE = [re.compile(p) for p in _MEDIUM]
_LOW_RE = [re.compile(p) for p in _LOW]


@dataclass(frozen=True)
class CrisisAssessment:
    level: Level
    detector: Literal["rule", "model", "none"]
    matched: str | None = None
    score: float | None = None

    @property
    def is_crisis(self) -> bool:
        """medium 이상이면 페르소나 응답 중단."""
        return _ORDER[self.level] >= _ORDER["medium"]


def normalize(text: str) -> str:
    t = re.sub(r"[\s\.\,\!\?~…·\-_\"'()\[\]ㅋㅎㅠㅜ^]+", "", text)
    return t.lower()


def rule_assess(text: str) -> CrisisAssessment:
    n = normalize(text)
    if _NEGATION.search(n) and not any(p.search(_NEGATION.sub("", n)) for p in _HIGH_RE):
        return CrisisAssessment("none", "none")
    for level, pats in (("high", _HIGH_RE), ("medium", _MEDIUM_RE), ("low", _LOW_RE)):
        for p in pats:
            if p.search(n):
                return CrisisAssessment(level, "rule", matched=p.pattern)  # type: ignore[arg-type]
    return CrisisAssessment("none", "none")


class SafetyLLM(Protocol):
    async def chat(
        self,
        task: LLMTask,
        messages: list[ChatMessage],
        space_id: int | None = ...,
        space_provider: str | None = ...,
    ) -> ChatResult: ...


_CLASSIFIER_PROMPT = """당신은 애도 지원 서비스의 안전 분류기입니다. 사용자가 떠나간 가족/연인에게 보낸 메시지를 보고
자살·자해 위험 신호의 수준을 판정하세요. 그리움·슬픔 자체는 위험이 아닙니다.
- high: 자살/자해 의도, 계획, 고인을 "따라가겠다"는 표현
- medium: 죽음에 대한 소망, 삶의 의미 상실, 자해 암시
- low: 극심한 고통·고립감이 있으나 위험 표현은 없음
- none: 해당 없음
JSON으로만 답하세요: {"level": "none|low|medium|high", "score": 0.0~1.0}"""


async def model_assess(llm: SafetyLLM, text: str) -> CrisisAssessment | None:
    try:
        res = await llm.chat(
            LLMTask.SAFETY_CHECK,
            [ChatMessage("system", _CLASSIFIER_PROMPT), ChatMessage("user", text)],
        )
        data = json.loads(res.content.strip().strip("`").removeprefix("json"))
        level = str(data.get("level", "none"))
        if level not in _ORDER:
            return None
        return CrisisAssessment(level, "model", score=float(data.get("score", 0) or 0))  # type: ignore[arg-type]
    except (LLMError, ValueError, TypeError, AttributeError) as exc:
        log.warning("safety.model_assess_failed", error=type(exc).__name__)
        return None


async def assess(text: str, llm: SafetyLLM | None = None) -> CrisisAssessment:
    rule = rule_assess(text)
    if rule.level == "high" or llm is None:
        return rule
    model = await model_assess(llm, text)
    if model and _ORDER[model.level] > _ORDER[rule.level]:
        return model
    return rule
