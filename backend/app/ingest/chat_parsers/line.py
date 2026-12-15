"""라인(LINE) 대화 내보내기 파서.

[LINE] 엄마님과의 대화          (또는 [LINE] Chat history with 엄마)
2021.05.03 월요일               (또는 2021/05/03(Mon), Mon, 05/03/2021)
오후 3:12\t엄마\t밥은 먹었니    (또는 15:12\t엄마\t...)
"""

from __future__ import annotations

import re
from datetime import date, datetime

from app.ingest.chat_parsers.base import RawMessage, append_continuation, parse_time

_DATE_YMD = re.compile(r"^(\d{4})[./-](\d{1,2})[./-](\d{1,2})")
_DATE_MDY = re.compile(r"^(?:\w{3},\s*)?(\d{1,2})/(\d{1,2})/(\d{4})")
_MSG = re.compile(
    r"^(?P<time>(?:(?:오전|오후|AM|PM)\s*)?\d{1,2}:\d{2}(?:\s*(?:AM|PM))?)\t(?P<name>[^\t]+)\t(?P<text>.*)$"
)


def _parse_date(line: str) -> date | None:
    line = line.strip()
    if m := _DATE_YMD.match(line):
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    if m := _DATE_MDY.match(line):
        return date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
    return None


class LineParser:
    name = "line"

    def detect(self, raw: str) -> bool:
        head = raw.lstrip("﻿")[:3000]
        return head.startswith("[LINE]") or bool(re.search(_MSG.pattern, head, re.M))

    def parse(self, raw: str) -> list[RawMessage]:
        out: list[RawMessage] = []
        current: date | None = None
        for line in raw.lstrip("﻿").splitlines():
            if line.startswith("[LINE]") or line.startswith("저장한 날짜") or line.startswith("Saved on"):
                continue
            if (m := _MSG.match(line)) and current is not None:
                time_text = m.group("time")
                # "3:12 PM" 형태 보정
                if re.search(r"\d\s*(AM|PM)$", time_text):
                    tm = re.match(r"(\d{1,2}:\d{2})\s*(AM|PM)", time_text)
                    if tm:
                        time_text = f"{tm.group(2)} {tm.group(1)}"
                hm = parse_time(time_text) or (0, 0)
                ts = datetime(current.year, current.month, current.day, hm[0], hm[1])
                out.append(RawMessage(m.group("name").strip(), ts, m.group("text").strip('"')))
                continue
            if "\t" not in line and (d := _parse_date(line)):
                current = d
                continue
            if out and line.strip():
                append_continuation(out, line)
        return out
