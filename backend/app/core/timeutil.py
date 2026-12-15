"""시각 규칙: DB에는 모든 시각을 naive UTC로 저장한다.
대화 내보내기 파일의 시각은 현지 시각(KST)으로 가정해 UTC로 변환한다.
API 응답은 UTCDateTime 으로 타임존(Z)을 명시해 내보낸다.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

from pydantic import PlainSerializer

DEFAULT_TZ_OFFSET = timedelta(hours=9)  # Asia/Seoul


def local_to_utc(dt: datetime, offset: timedelta = DEFAULT_TZ_OFFSET) -> datetime:
    return dt - offset


def utc_to_local(dt: datetime, offset: timedelta = DEFAULT_TZ_OFFSET) -> datetime:
    return dt + offset


def _ser(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.isoformat().replace("+00:00", "Z")


UTCDateTime = Annotated[datetime, PlainSerializer(_ser, return_type=str)]
