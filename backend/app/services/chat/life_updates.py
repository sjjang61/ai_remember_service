"""사용자가 대화 중 알려준 근황 감지 → user_life_updates (CLAUDE.md 9.4)."""

from __future__ import annotations

import re

from app.ingest.pii import mask_pii

_EVENTS = (
    r"취직|취업|입사|합격|붙었|결혼|약혼|이사|졸업|입학|임신|출산|태어났|승진|퇴사|이직|개업|창업|"
    r"전역|제대|수술|퇴원|입원|자격증|면허|첫\s?월급|집을\s?샀|차를\s?샀"
)
_PATTERN = re.compile(rf"(나|내가|저|제가|우리|이번에|드디어|오늘|어제|요즘).{{0,30}}({_EVENTS})")


def detect_life_update(text: str) -> str | None:
    if "?" in text and not re.search(r"(했어|했다|했어요|됐어|됐다)", text):
        return None  # 질문은 근황이 아님
    m = _PATTERN.search(text)
    if not m:
        return None
    return mask_pii(text.strip())[:300]
