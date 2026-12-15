"""DB_NAME 데이터베이스가 없으면 생성한다 (utf8mb4_0900_ai_ci).

공용 MySQL 컨테이너를 쓰는 로컬 환경용: `uv run python -m app.db.create_database`
테이블은 만들지 않는다 — 스키마는 반드시 Alembic 마이그레이션으로 관리한다.
"""

from __future__ import annotations

import asyncio
import re

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings


async def create_database() -> None:
    s = get_settings()
    if not re.fullmatch(r"[A-Za-z0-9_]+", s.db_name):
        raise SystemExit(f"DB_NAME 은 영문·숫자·밑줄만 사용할 수 있습니다: {s.db_name!r}")
    engine = create_async_engine(s.make_database_url(None))
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    f"CREATE DATABASE IF NOT EXISTS `{s.db_name}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
                )
            )
    finally:
        await engine.dispose()
    print(f"database ready: {s.db_name} @ {s.db_host}:{s.db_port}")


if __name__ == "__main__":
    asyncio.run(create_database())
