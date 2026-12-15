"""기존 사진의 내용 분석 일괄 등록 — 사진 내용 분석이 도입되기 전에 올린 사진용.

    uv run python -m app.workers.backfill_photo_contents          # 워커 큐에 넣기 (워커가 처리)
    uv run python -m app.workers.backfill_photo_contents --inline # 이 프로세스에서 바로 처리

태스크가 멱등이라 여러 번 실행해도 이미 처리한 사진은 건너뛴다.
"""

from __future__ import annotations

import asyncio
import sys

from sqlalchemy import distinct, select
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.db.models import Photo


async def _space_ids() -> list[int]:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            rows = await conn.execute(
                select(distinct(Photo.space_id)).where(Photo.content_indexed_at.is_(None))
            )
            return sorted(int(r[0]) for r in rows)
    finally:
        await engine.dispose()


def main() -> None:
    inline = "--inline" in sys.argv
    space_ids = asyncio.run(_space_ids())
    if not space_ids:
        print("분석할 사진이 없습니다.")
        return
    if inline:
        from app.workers.tasks import _run

        for sid in space_ids:
            _run("index_photo_contents", space_id=sid)
            print(f"space {sid}: 완료")
    else:
        from app.workers.dispatch import enqueue

        for sid in space_ids:
            enqueue("index_photo_contents", space_id=sid)
        print(f"{len(space_ids)}개 공간을 워커 큐에 넣었습니다.")


if __name__ == "__main__":
    main()
