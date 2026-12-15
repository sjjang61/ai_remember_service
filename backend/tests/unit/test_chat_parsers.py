"""채팅 파서 골든 파일 테스트 (CLAUDE.md 15.4) — 카톡 PC/안드로이드/iOS/CSV, 라인, SMS, 일반 텍스트."""

from __future__ import annotations

from datetime import datetime

import pytest

from app.ingest.chat_parsers import UnsupportedChatFormatError, decode_bytes, parse_chat
from tests.conftest import FIXTURES

CHATS = FIXTURES / "chats"

# 모든 포맷이 같은 대화를 담고 있다 → 같은 결과로 정규화되어야 함
GOLDEN_COMMON = [
    ("엄마", datetime(2021, 5, 3, 15, 12), "우리 딸 밥은 먹었니"),
    ("지은", datetime(2021, 5, 3, 15, 15), "응 먹었어 ㅎㅎ"),
    ("엄마", datetime(2021, 5, 3, 15, 16), "잘했네\n조심히 다녀와~"),
]


def _load(name: str) -> tuple[str, list[tuple[str, datetime | None, str]]]:
    fmt, msgs = parse_chat(decode_bytes((CHATS / name).read_bytes()))
    return fmt, [(m.speaker, m.sent_at, m.content) for m in msgs]


def test_kakao_pc_golden() -> None:
    fmt, msgs = _load("kakao_pc.txt")
    assert fmt == "kakao_pc"
    assert msgs[:3] == GOLDEN_COMMON
    assert msgs[3] == ("엄마", datetime(2021, 5, 3, 15, 16), "사진")
    # 날짜 경계: 다음 날 '오전 12:05' → 00:05
    assert msgs[4] == ("지은", datetime(2021, 5, 4, 0, 5), "엄마 자?")
    assert msgs[5] == ("엄마", datetime(2021, 5, 4, 0, 30), "이제 자려고 ㅋㅋ")
    assert len(msgs) == 6


def test_kakao_pc_v2_golden() -> None:
    """신규 PC 내보내기: 상자 문자 날짜 구분선, 이름에 대괄호 없음 (공백 포함 이름, 본문 속 ':' 허용)."""
    fmt, msgs = _load("kakao_pc_v2.txt")
    assert fmt == "kakao_pc"
    assert msgs[:3] == GOLDEN_COMMON
    assert msgs[3] == ("큰 이모", datetime(2021, 5, 3, 15, 20), "다들 저녁에 봐: 7시")
    assert msgs[4] == ("지은", datetime(2021, 5, 4, 0, 5), "엄마 자?")
    assert len(msgs) == 5


def test_kakao_android_golden() -> None:
    fmt, msgs = _load("kakao_android.txt")
    assert fmt == "kakao_android"
    assert msgs[:3] == GOLDEN_COMMON
    # 시스템 라인("들어왔습니다")은 메시지로 취급하지 않음, 오후 12시는 정오
    assert msgs[3] == ("엄마", datetime(2021, 5, 3, 12, 1), "점심이다")
    assert len(msgs) == 4


def test_kakao_ios_golden() -> None:
    fmt, msgs = _load("kakao_ios.txt")
    assert fmt == "kakao_ios"
    assert msgs[:3] == GOLDEN_COMMON  # 24시간 표기(15:15)와 오전/오후 표기 혼재
    assert msgs[3] == ("엄마", datetime(2021, 5, 3, 0, 0), "자정 메시지")


def test_kakao_csv_golden() -> None:
    fmt, msgs = _load("kakao.csv")
    assert fmt == "kakao_csv"
    assert msgs == GOLDEN_COMMON


def test_line_golden() -> None:
    fmt, msgs = _load("line.txt")
    assert fmt == "line"
    assert msgs == GOLDEN_COMMON


def test_sms_xml_golden() -> None:
    fmt, msgs = _load("sms.xml")
    assert fmt == "sms_xml"
    # SMS 백업의 epoch(UTC)는 KST 현지 시각으로 변환되어 다른 포맷과 동일
    assert msgs == [
        ("엄마", datetime(2021, 5, 3, 15, 12), "우리 딸 밥은 먹었니"),
        ("나", datetime(2021, 5, 3, 15, 15), "응 먹었어 ㅎㅎ"),
        ("엄마", datetime(2021, 5, 3, 15, 16), "잘했네 조심히 다녀와~"),
    ]


def test_sms_xml_rejects_entities() -> None:
    evil = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "boom">]><smses><sms body="&e;" type="1"/></smses>'
    with pytest.raises(ValueError):
        parse_chat(evil)


def test_plain_golden() -> None:
    fmt, msgs = _load("plain.txt")
    assert fmt == "plain"
    assert msgs == GOLDEN_COMMON


def test_plain_without_timestamps() -> None:
    fmt, msgs = parse_chat("엄마: 밥 먹어\n지은: 응\n엄마: 그래")
    assert fmt == "plain"
    assert [(m.speaker, m.sent_at) for m in msgs] == [("엄마", None), ("지은", None), ("엄마", None)]


def test_unsupported_format() -> None:
    with pytest.raises(UnsupportedChatFormatError):
        parse_chat("그냥 아무 문장입니다.\n형식이 없어요.\n정말로요.")


def test_decode_cp949() -> None:
    raw = "엄마: 밥 먹어".encode("cp949")
    assert decode_bytes(raw) == "엄마: 밥 먹어"
