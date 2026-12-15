from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.ingest.chat_parsers.base import RawMessage
from app.ingest.cleaning import (
    chunk_thread,
    classify_content,
    clean_messages,
    fill_missing_timestamps,
    split_threads,
)
from app.ingest.pii import contains_pii, mask_pii


@pytest.mark.parametrize(
    ("text", "token"),
    [
        ("내 번호 010-1234-5678 이야", "[전화번호]"),
        ("01012345678로 전화해", "[전화번호]"),
        ("+82 10 1234 5678", "[전화번호]"),
        ("집 전화 02-123-4567", "[전화번호]"),
        ("주민번호 900101-1234567", "[주민번호]"),
        ("카드 1234-5678-9012-3456", "[카드번호]"),
        ("국민 123-45-678901 으로 보내", "[계좌번호]"),
        ("메일은 test.user@example.com", "[이메일]"),
        ("주소는 테헤란로 123 이야", "[주소]"),
        ("101동 1203호로 와", "[주소]"),
    ],
)
def test_mask_pii(text: str, token: str) -> None:
    masked = mask_pii(text)
    assert token in masked
    assert not contains_pii(masked.replace(token, ""))


@pytest.mark.parametrize("text", ["밥은 먹었니", "3시에 보자", "2021년 5월 3일", "ㅋㅋㅋ 100점"])
def test_mask_pii_keeps_normal_text(text: str) -> None:
    assert mask_pii(text) == text


def test_classify_content() -> None:
    assert classify_content("사진") == "photo"
    assert classify_content("이모티콘") == "emoticon"
    assert classify_content("삭제된 메시지입니다.") == "system"
    assert classify_content("밥 먹었어?") == "text"


def _msgs() -> list[RawMessage]:
    t = datetime(2021, 5, 3, 15, 0)
    return [
        RawMessage("엄마", t, "밥 먹었니 010-1111-2222"),
        RawMessage("지은", t + timedelta(minutes=1), "응"),
        RawMessage("이모", t + timedelta(minutes=2), "나도 왔다"),  # 제3자 → 제외
        RawMessage("엄마", t + timedelta(minutes=2), "밥 먹었니 010-1111-2222"),  # 다른 시각 → 유지
        RawMessage("엄마", t + timedelta(minutes=2), "밥 먹었니 010-1111-2222"),  # 완전 중복 → 제거
        RawMessage("엄마", t + timedelta(minutes=40), "잘 자"),  # 30분 이상 공백 → 새 세션
    ]


def test_clean_excludes_third_party_masks_and_dedupes() -> None:
    cleaned = clean_messages(_msgs(), {"엄마": "deceased", "지은": "user", "이모": "other"})
    assert [c.speaker_role for c in cleaned] == ["deceased", "user", "deceased", "deceased"]
    assert all("010-1111-2222" not in c.content for c in cleaned)
    assert "[전화번호]" in cleaned[0].content


def test_unmapped_speaker_is_excluded() -> None:
    cleaned = clean_messages(_msgs(), {"엄마": "deceased"})
    assert {c.speaker_role for c in cleaned} == {"deceased"}


def test_split_threads_30min_gap() -> None:
    cleaned = clean_messages(_msgs(), {"엄마": "deceased", "지은": "user"})
    threads = split_threads(cleaned)
    assert [len(t) for t in threads] == [3, 1]


def test_chunk_thread_respects_size() -> None:
    cleaned = clean_messages(
        [RawMessage("엄마", datetime(2021, 1, 1, 0, i), "가" * 300) for i in range(5)], {"엄마": "deceased"}
    )
    chunks = chunk_thread(cleaned, {"deceased": "그 사람"})
    assert len(chunks) >= 2
    assert all(len(c) <= 800 + 20 for c in chunks)


def test_fill_missing_timestamps() -> None:
    msgs = [
        RawMessage("a", None, "1"),
        RawMessage("b", datetime(2021, 1, 1), "2"),
        RawMessage("a", None, "3"),
    ]
    fill_missing_timestamps(msgs, base=datetime(2020, 1, 1))
    assert msgs[0].sent_at == datetime(2020, 1, 1)
    assert msgs[2].sent_at == datetime(2021, 1, 1, 0, 0, 1)
