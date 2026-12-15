from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass
class RawMessage:
    speaker: str
    sent_at: datetime | None  # 파일에 기록된 현지 시각(naive). 없으면 None
    content: str


class ChatParser(Protocol):
    name: str

    def detect(self, raw: str) -> bool: ...

    def parse(self, raw: str) -> list[RawMessage]: ...


_AMPM = re.compile(r"(오전|오후|AM|PM|am|pm)\s*(\d{1,2}):(\d{2})")


def to_24h(ampm: str | None, hour: int) -> int:
    """'오후 3' → 15, '오전 12' → 0."""
    if ampm is None:
        return hour
    is_pm = ampm in ("오후", "PM", "pm")
    if hour == 12:
        return 12 if is_pm else 0
    return hour + 12 if is_pm else hour


def parse_time(text: str) -> tuple[int, int] | None:
    """'오후 3:12' / '15:12' / 'PM 3:12' → (15, 12)."""
    text = text.strip()
    m = _AMPM.search(text)
    if m:
        return to_24h(m.group(1), int(m.group(2))), int(m.group(3))
    m2 = re.search(r"(\d{1,2}):(\d{2})", text)
    if m2:
        return int(m2.group(1)), int(m2.group(2))
    return None


def append_continuation(messages: list[RawMessage], line: str) -> None:
    """여러 줄 메시지: 헤더 패턴에 맞지 않는 줄은 직전 메시지에 이어 붙인다."""
    if messages:
        messages[-1].content += "\n" + line
