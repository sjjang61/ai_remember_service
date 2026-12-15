"""SMS Backup & Restore XML 파서.

<smses><sms address="..." date="1620022320000" type="1" body="..." contact_name="엄마"/></smses>
type 1 = 받은 문자(상대), 2 = 보낸 문자(나).
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime

from app.ingest.chat_parsers.base import RawMessage

ME = "나"


def _ts(ms: str | None) -> datetime | None:
    if not ms:
        return None
    try:
        # SMS 백업의 date는 UTC epoch ms → 현지(KST) 기준으로 저장되는 다른 포맷과 맞추기 위해 +9h
        from datetime import UTC, timedelta, timezone

        kst = timezone(timedelta(hours=9))
        return datetime.fromtimestamp(int(ms) / 1000, tz=UTC).astimezone(kst).replace(tzinfo=None)
    except (ValueError, OSError):
        return None


class SmsXmlParser:
    name = "sms_xml"

    def detect(self, raw: str) -> bool:
        head = raw.lstrip("﻿")[:500]
        return "<smses" in head or ("<?xml" in head and "<sms " in raw[:5000])

    def parse(self, raw: str) -> list[RawMessage]:
        # 외부 엔티티 확장 차단을 위해 DOCTYPE 포함 입력은 거부
        if "<!DOCTYPE" in raw or "<!ENTITY" in raw:
            raise ValueError("DOCTYPE/ENTITY not allowed in SMS XML")
        root = ET.fromstring(raw.lstrip("﻿").encode("utf-8"))
        out: list[RawMessage] = []
        for el in root:
            if el.tag == "sms":
                body = el.get("body") or ""
                other = el.get("contact_name") or el.get("address") or "상대방"
                if other == "(Unknown)":
                    other = el.get("address") or "상대방"
                speaker = ME if el.get("type") == "2" else other
                out.append(RawMessage(speaker, _ts(el.get("date")), body))
            elif el.tag == "mms":
                texts = [p.get("text") or "" for p in el.iter("part") if p.get("ct") == "text/plain"]
                if not any(texts):
                    continue
                other = el.get("contact_name") or el.get("address") or "상대방"
                speaker = ME if el.get("msg_box") == "2" else other
                out.append(RawMessage(speaker, _ts(el.get("date")), "\n".join(t for t in texts if t)))
        out.sort(key=lambda m: m.sent_at or datetime.min)
        return out
