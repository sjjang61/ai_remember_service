"""PII 마스킹 (CLAUDE.md 2.3). 인제스트 단계에서 저장 전에 적용하고, LLM 전송 전에도 재적용한다."""

from __future__ import annotations

import re

# 순서 중요: 더 구체적인 패턴(주민번호/카드)을 먼저
_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b\d{6}\s?-\s?[1-8]\d{6}\b"), "[주민번호]"),
    (re.compile(r"\b\d{4}[- ]\d{4}[- ]\d{4}[- ]\d{4}\b"), "[카드번호]"),
    (re.compile(r"(?<!\d)(?:\+82[- ]?)?0?1[016789][- .]?\d{3,4}[- .]?\d{4}(?!\d)"), "[전화번호]"),
    (re.compile(r"(?<!\d)0(?:2|[3-6][1-5])[- .]?\d{3,4}[- .]?\d{4}(?!\d)"), "[전화번호]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[이메일]"),
    # 계좌번호: 하이픈으로 구분된 10~16자리 숫자 묶음 (전화번호 처리 이후)
    (re.compile(r"(?<!\d)\d{2,6}-\d{2,6}-\d{2,8}(?:-\d{1,6})?(?!\d)"), "[계좌번호]"),
    (re.compile(r"(?<!\d)\d{11,16}(?!\d)"), "[계좌번호]"),
    # 도로명/지번 주소의 상세 부분
    (
        re.compile(r"[가-힣]+(?:로|길)\s?\d+(?:번길)?(?:\s?\d+)?(?:-\d+)?(?:\s?[,]?\s?\d+동)?(?:\s?\d+호)?"),
        "[주소]",
    ),
    (re.compile(r"[가-힣]+(?:동|리)\s\d+(?:-\d+)?번지?"), "[주소]"),
    (re.compile(r"\d+동\s?\d+호"), "[주소]"),
]


def mask_pii(text: str) -> str:
    for pat, repl in _PATTERNS:
        text = pat.sub(repl, text)
    return text


def contains_pii(text: str) -> bool:
    return any(p.search(text) for p, _ in _PATTERNS)
