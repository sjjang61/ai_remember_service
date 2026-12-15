"""카카오톡 내보내기 파서. PC(Windows), 안드로이드, iOS, CSV(Mac/PC) 포맷을 지원한다.

PC:       --------------- 2021년 5월 3일 월요일 ---------------
          [엄마] [오후 3:12] 밥은 먹었니
PC(신규): ────── 2021년 5월 3일 월요일 ──────      (이름에 대괄호 없음)
          엄마 [오후 3:12] 밥은 먹었니
Android:  2021년 5월 3일 오후 3:12, 엄마 : 밥은 먹었니
iOS:      2021. 5. 3. 오후 3:12, 엄마 : 밥은 먹었니   (또는 2021. 5. 3. 15:12, ...)
CSV:      Date,User,Message  /  2021-05-03 15:12:00,"엄마","밥은 먹었니"
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime

from app.ingest.chat_parsers.base import RawMessage, append_continuation, parse_time

# 구분선은 '-' 또는 상자 그리기 문자('─', '━')
_PC_DATE = re.compile(r"^[-─━]+\s*(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일.*?[-─━]+\s*$")
_PC_TIME = r"(?:오전|오후)\s*\d{1,2}:\d{2}|\d{1,2}:\d{2}"
# [이름] [오후 3:12] 메시지  /  이름 [오후 3:12] 메시지
_PC_MSG = re.compile(
    r"^(?:\[(?P<bname>[^\]]+)\]\s*|(?P<name>[^\[\]\s][^\[\]]*?)\s)"
    rf"\[(?P<time>{_PC_TIME})\]\s?(?P<text>.*)$"
)

_ANDROID_MSG = re.compile(
    r"^(?P<y>\d{4})년\s*(?P<m>\d{1,2})월\s*(?P<d>\d{1,2})일\s*(?P<time>(?:오전|오후)\s*\d{1,2}:\d{2}|\d{1,2}:\d{2})"
    r",\s*(?P<name>.+?)\s:\s(?P<text>.*)$"
)
_ANDROID_DATE_ONLY = re.compile(r"^\d{4}년\s*\d{1,2}월\s*\d{1,2}일\s*\S+요일\s*$")

_IOS_MSG = re.compile(
    r"^(?P<y>\d{4})\.\s*(?P<m>\d{1,2})\.\s*(?P<d>\d{1,2})\.\s*"
    r"(?P<time>(?:오전|오후)\s*\d{1,2}:\d{2}|\d{1,2}:\d{2})"
    r",\s*(?P<name>.+?)\s:\s(?P<text>.*)$"
)
_IOS_SYSTEM = re.compile(
    r"^\d{4}\.\s*\d{1,2}\.\s*\d{1,2}\.\s*(?:(?:오전|오후)\s*)?\d{1,2}:\d{2}[,:]?\s*[^:]*$"
)
_IOS_DATE_ONLY = re.compile(r"^\d{4}년\s*\d{1,2}월\s*\d{1,2}일\s*\S+요일\s*$")

_HEADER_HINTS = ("님과 카카오톡 대화", "저장한 날짜", "카카오톡 대화", "Talk_")


def _dt(y: str, m: str, d: str, time_text: str) -> datetime:
    hm = parse_time(time_text) or (0, 0)
    return datetime(int(y), int(m), int(d), hm[0], hm[1])


class KakaoPCParser:
    name = "kakao_pc"

    def detect(self, raw: str) -> bool:
        head = raw[:5000]
        return bool(re.search(_PC_DATE.pattern, head, re.M)) and bool(re.search(_PC_MSG.pattern, head, re.M))

    def parse(self, raw: str) -> list[RawMessage]:
        out: list[RawMessage] = []
        current: date | None = None
        for line in raw.splitlines():
            if m := _PC_DATE.match(line):
                current = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                continue
            if (m2 := _PC_MSG.match(line)) and current is not None:
                hm = parse_time(m2.group("time"))
                if hm is None:
                    append_continuation(out, line)
                    continue
                ts = datetime(current.year, current.month, current.day, hm[0], hm[1])
                name = m2.group("bname") or m2.group("name")
                out.append(RawMessage(name.strip(), ts, m2.group("text")))
                continue
            if out and line.strip() and not any(h in line for h in _HEADER_HINTS):
                append_continuation(out, line)
        return out


class KakaoAndroidParser:
    name = "kakao_android"

    def detect(self, raw: str) -> bool:
        return any(_ANDROID_MSG.match(line) for line in raw.splitlines()[:300])

    def parse(self, raw: str) -> list[RawMessage]:
        out: list[RawMessage] = []
        for line in raw.splitlines():
            if m := _ANDROID_MSG.match(line):
                out.append(
                    RawMessage(
                        m.group("name").strip(), _dt(m["y"], m["m"], m["d"], m["time"]), m.group("text")
                    )
                )
            elif _ANDROID_DATE_ONLY.match(line) or re.match(r"^\d{4}년.*\d{1,2}:\d{2}", line):
                # 날짜 헤더 또는 "…님이 들어왔습니다" 같은 시스템 라인
                continue
            elif out and line.strip() and not any(h in line for h in _HEADER_HINTS):
                append_continuation(out, line)
        return out


class KakaoIOSParser:
    name = "kakao_ios"

    def detect(self, raw: str) -> bool:
        return any(_IOS_MSG.match(line) for line in raw.splitlines()[:300])

    def parse(self, raw: str) -> list[RawMessage]:
        out: list[RawMessage] = []
        for line in raw.splitlines():
            if m := _IOS_MSG.match(line):
                out.append(
                    RawMessage(
                        m.group("name").strip(), _dt(m["y"], m["m"], m["d"], m["time"]), m.group("text")
                    )
                )
            elif _IOS_DATE_ONLY.match(line) or _IOS_SYSTEM.match(line):
                continue
            elif out and line.strip() and not any(h in line for h in _HEADER_HINTS):
                append_continuation(out, line)
        return out


class KakaoCSVParser:
    name = "kakao_csv"

    def detect(self, raw: str) -> bool:
        first = raw.lstrip("\ufeff").splitlines()[0] if raw.strip() else ""
        return first.replace(" ", "").lower().startswith("date,user,message")

    def parse(self, raw: str) -> list[RawMessage]:
        reader = csv.DictReader(io.StringIO(raw.lstrip("\ufeff")))
        out: list[RawMessage] = []
        for row in reader:
            norm = {k.strip().lower(): (v or "") for k, v in row.items() if k}
            try:
                ts = datetime.fromisoformat(norm["date"].strip())
            except ValueError:
                ts = None
            out.append(RawMessage(norm["user"].strip(), ts, norm["message"]))
        return out
