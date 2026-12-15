"""일반 텍스트 `이름: 메시지` 파서 (선택적으로 앞에 날짜/시각).

2021-05-03 15:12 엄마: 밥은 먹었니
엄마: 밥은 먹었니
"""

from __future__ import annotations

import re
from datetime import datetime

from app.ingest.chat_parsers.base import RawMessage, append_continuation

_TS_LINE = re.compile(
    r"^\[?(?P<ts>\d{4}[-./]\d{1,2}[-./]\d{1,2}[ T]\d{1,2}:\d{2}(?::\d{2})?)\]?\s+(?P<name>[^:：]{1,30})[:：]\s?(?P<text>.*)$"
)
_LINE = re.compile(r"^(?P<name>[^:：\s][^:：]{0,29})[:：]\s?(?P<text>.*)$")


def _parse_ts(s: str) -> datetime | None:
    s = re.sub(r"[./]", "-", s)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


class PlainTextParser:
    name = "plain"

    def detect(self, raw: str) -> bool:
        lines = [ln for ln in raw.splitlines()[:200] if ln.strip()]
        if not lines:
            return False
        hits = sum(1 for ln in lines if _TS_LINE.match(ln) or _LINE.match(ln))
        return hits / len(lines) >= 0.5

    def parse(self, raw: str) -> list[RawMessage]:
        out: list[RawMessage] = []
        for line in raw.lstrip("﻿").splitlines():
            if m := _TS_LINE.match(line):
                out.append(RawMessage(m.group("name").strip(), _parse_ts(m.group("ts")), m.group("text")))
            elif (m2 := _LINE.match(line)) and not line.startswith(("http:", "https:")):
                out.append(RawMessage(m2.group("name").strip(), None, m2.group("text")))
            elif line.strip():
                append_continuation(out, line)
        return out
