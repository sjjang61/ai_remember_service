"""정제·세션 분할 (CLAUDE.md 8.1-4,5). 순수 함수 — DB 의존 없음."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.ingest.chat_parsers.base import RawMessage
from app.ingest.pii import mask_pii

THREAD_GAP = timedelta(minutes=30)

_SYSTEM_PATTERNS = [
    re.compile(r"^삭제된 메시지입니다\.?$"),
    re.compile(r"^메시지가 삭제되었습니다\.?$"),
    re.compile(r"^(?:.+님이 )?(?:들어왔습니다|나갔습니다|초대했습니다).*$"),
    re.compile(r"^파일:\s"),
    re.compile(r"^(?:보이스톡|페이스톡)\s"),
    re.compile(r"^(?:송금|정산|선물하기)"),
    re.compile(r"^(?:Deleted message|This message was deleted)$", re.I),
]
_PHOTO = re.compile(r"^(?:사진|동영상|사진 \d+장|<사진 읽지 않음>|Photo|Video|\[사진\]|\[동영상\])$", re.I)
_EMOTICON = re.compile(r"^(?:이모티콘|\(이모티콘\)|Emoticon|Sticker|스티커|\[스티커\])$", re.I)


def classify_content(text: str) -> str:
    t = text.strip()
    if _PHOTO.match(t):
        return "photo"
    if _EMOTICON.match(t):
        return "emoticon"
    if not t or any(p.match(t) for p in _SYSTEM_PATTERNS):
        return "system"
    return "text"


@dataclass
class CleanMessage:
    speaker_role: str  # deceased/user
    sent_at: datetime
    content: str
    content_type: str


def speaker_counts(messages: list[RawMessage]) -> Counter[str]:
    return Counter(m.speaker for m in messages)


def fill_missing_timestamps(messages: list[RawMessage], base: datetime) -> None:
    """시각이 없는 메시지는 직전 메시지 +1초 (없으면 base) 로 채운다."""
    prev: datetime | None = None
    for m in messages:
        if m.sent_at is None:
            m.sent_at = (prev + timedelta(seconds=1)) if prev else base
        prev = m.sent_at


def clean_messages(messages: list[RawMessage], mapping: dict[str, str]) -> list[CleanMessage]:
    """화자 매핑 적용 + 'other' 제외(제3자 프라이버시) + PII 마스킹 + 중복 제거."""
    out: list[CleanMessage] = []
    seen: set[tuple[str, datetime, str]] = set()
    for m in messages:
        role = mapping.get(m.speaker)
        if role not in ("deceased", "user") or m.sent_at is None:
            continue
        content = mask_pii(m.content.strip())
        key = (role, m.sent_at, content)
        if key in seen:
            continue
        seen.add(key)
        out.append(CleanMessage(role, m.sent_at, content, classify_content(content)))
    out.sort(key=lambda c: c.sent_at)
    return out


def split_threads(messages: list[CleanMessage], gap: timedelta = THREAD_GAP) -> list[list[CleanMessage]]:
    threads: list[list[CleanMessage]] = []
    for m in messages:
        if threads and m.sent_at - threads[-1][-1].sent_at < gap:
            threads[-1].append(m)
        else:
            threads.append([m])
    return threads


def chunk_thread(thread: list[CleanMessage], labels: dict[str, str], max_chars: int = 800) -> list[str]:
    """세션 단위 청크(최대 ~800자) — RAG 인덱싱용 (CLAUDE.md 8.1-6)."""
    chunks: list[str] = []
    buf: list[str] = []
    size = 0
    for m in thread:
        if m.content_type != "text":
            continue
        line = f"{labels.get(m.speaker_role, m.speaker_role)}: {m.content}"
        if buf and size + len(line) > max_chars:
            chunks.append("\n".join(buf))
            buf, size = [], 0
        buf.append(line[:max_chars])
        size += len(line) + 1
    if buf:
        chunks.append("\n".join(buf))
    return chunks
