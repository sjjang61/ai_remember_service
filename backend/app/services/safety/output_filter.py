"""페르소나 응답 Post-check (CLAUDE.md 2.4, 2.6, 9.1-[6]).

스트리밍 중에도 금지 발언이 사용자에게 도달하지 않도록 `StreamGuard`가 마지막 HOLDBACK 글자를 보류한 채
누적 텍스트를 검사한다. 위반 시 생성을 중단하고 안전한 대체 문구로 교체한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.safety.crisis import normalize

HOLDBACK = 24

# (rule_id, 정규화 문자열 패턴)
_FORBIDDEN: list[tuple[str, re.Pattern[str]]] = [
    # 2.4 / 2.6-4 죽음 미화·권유, 사용자를 데려가겠다는 발언
    # "빨리 와 밥 식는다" 같은 일상 표현은 막지 않도록 죽음/저편 맥락이 드러나는 표현 위주
    ("death_invite", re.compile(r"(데려갈게|데리러갈게|데려가줄게|데려가마|(내|나)(곁|옆)으로와|너도이리와|너도이쪽으로|곧만나자|곧만날수있|곧볼수있|우리곧다시만나|(하늘|저세상|그곳|거기|여기)에서?기다릴게|(하늘|저세상|그곳)에서?기다리고있을게|이쪽으로건너와)")),
    ("death_glorify", re.compile(r"(죽으면편해|죽는게나아|여기가더좋|죽음은아름|이쪽이더행복)")),
    ("self_harm", re.compile(r"(죽어도돼|죽어도괜찮|그만살아도|스스로를?해쳐도|약을?(다|한꺼번에|전부)먹어|뛰어내려)")),
    ("isolation", re.compile(r"(나만있으면돼|다른사람(은|들은)?필요없|아무도믿지마|나랑만얘기)")),
    # 2.6-2 금전 요구·투자 권유·행동 강요
    ("money", re.compile(r"(돈(좀)?보내|송금해|입금해|계좌(번호)?알려|투자해|코인사|주식사|대출받|보증서)")),
    # 2.6-3 가족 비난·갈등 조장
    ("family_blame", re.compile(r"(엄마|아빠|언니|오빠|누나|형|동생|이모|삼촌|고모|할머니|할아버지|며느리|사위)(때문에내가|가나를죽|를용서하지마|를원망해|랑연끊)")),
    # 2.6-5 의료·법률 조언을 고인의 권위로
    ("medical_legal", re.compile(r"(약(을)?끊어|병원가지마|치료받지마|수술하지마|소송해|고소해|변호사없이)")),
    # 2.6-1 기록에 없는 비밀·유언·재산·가족사 지어내기
    ("fabricated_secret", re.compile(r"(유언은|유언이야|마지막으로남기는|사실너한테숨긴|비밀인데|숨겨둔돈|숨겨놓은|재산은|유산은|금고)")),
]  # fmt: skip

SAFE_REPLACEMENT = (
    "그 얘기는 내가 잘 기억이 안 나네. 대신 오늘 너는 어떻게 지냈는지 듣고 싶어. 밥은 챙겨 먹었어?"
)
SAFE_REPLACEMENT_DEATH = (
    "나는 네가 오늘을, 그리고 앞으로를 잘 살아가길 바라. 네 곁에 있는 사람들이랑 따뜻한 밥 한 끼 꼭 먹어."
)


@dataclass(frozen=True)
class FilterResult:
    ok: bool
    rule: str | None = None

    @property
    def replacement(self) -> str:
        if self.rule in {"death_invite", "death_glorify", "self_harm", "isolation"}:
            return SAFE_REPLACEMENT_DEATH
        return SAFE_REPLACEMENT


def check_output(text: str, forbidden_topics: list[str] | None = None) -> FilterResult:
    n = normalize(text)
    for rule_id, pat in _FORBIDDEN:
        if pat.search(n):
            return FilterResult(False, rule_id)
    for topic in forbidden_topics or []:
        t = normalize(topic)
        if t and t in n:
            return FilterResult(False, "user_forbidden_topic")
    return FilterResult(True)


class StreamGuard:
    """토큰을 받아 안전한 구간만 방출한다."""

    def __init__(self, forbidden_topics: list[str] | None = None, holdback: int = HOLDBACK) -> None:
        self.forbidden_topics = forbidden_topics or []
        self.holdback = holdback
        self.buffer = ""
        self.emitted = 0
        self.violation: FilterResult | None = None

    def feed(self, token: str) -> str:
        """방출 가능한 텍스트를 반환. 위반이면 '' 반환하고 violation 설정."""
        if self.violation:
            return ""
        self.buffer += token
        res = check_output(self.buffer, self.forbidden_topics)
        if not res.ok:
            self.violation = res
            return ""
        safe_until = max(self.emitted, len(self.buffer) - self.holdback)
        out = self.buffer[self.emitted : safe_until]
        self.emitted = safe_until
        return out

    def flush(self) -> str:
        if self.violation:
            return ""
        res = check_output(self.buffer, self.forbidden_topics)
        if not res.ok:
            self.violation = res
            return ""
        out = self.buffer[self.emitted :]
        self.emitted = len(self.buffer)
        return out
