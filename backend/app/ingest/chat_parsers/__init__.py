"""포맷 자동 감지 후 파서 선택 (CLAUDE.md 8.1-2). 구체적인 포맷부터 검사한다."""

from __future__ import annotations

from app.ingest.chat_parsers.base import ChatParser, RawMessage
from app.ingest.chat_parsers.kakao import KakaoAndroidParser, KakaoCSVParser, KakaoIOSParser, KakaoPCParser
from app.ingest.chat_parsers.line import LineParser
from app.ingest.chat_parsers.plain import PlainTextParser
from app.ingest.chat_parsers.sms_xml import SmsXmlParser

PARSERS: list[ChatParser] = [
    SmsXmlParser(),
    KakaoCSVParser(),
    KakaoPCParser(),
    KakaoAndroidParser(),
    KakaoIOSParser(),
    LineParser(),
    PlainTextParser(),
]


class UnsupportedChatFormatError(ValueError):
    pass


def decode_bytes(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp949", "utf-16"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise UnsupportedChatFormatError("텍스트 인코딩을 인식할 수 없습니다.")


def detect_parser(raw: str) -> ChatParser:
    for p in PARSERS:
        if p.detect(raw):
            return p
    raise UnsupportedChatFormatError("지원하지 않는 대화 파일 형식입니다.")


def parse_chat(raw: str) -> tuple[str, list[RawMessage]]:
    parser = detect_parser(raw)
    return parser.name, parser.parse(raw)


__all__ = [
    "PARSERS",
    "RawMessage",
    "UnsupportedChatFormatError",
    "decode_bytes",
    "detect_parser",
    "parse_chat",
]
