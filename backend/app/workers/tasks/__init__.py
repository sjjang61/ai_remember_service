"""Celery 태스크 (얇은 래퍼). 각 태스크는 이벤트 루프마다 새 DB 엔진을 만들고(NullPool) 종료 시 폐기한다."""

from __future__ import annotations

import asyncio
from typing import Any

from botocore.exceptions import ConnectTimeoutError, EndpointConnectionError
from celery import Task
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.ingest.photo.geocode import Geocoder
from app.llm.registry import get_llm_registry
from app.storage.s3 import get_storage
from app.vector.store import get_vector_store
from app.workers.celery_app import celery_app
from app.workers.dispatch import enqueue
from app.workers.pipeline import WorkerDeps, run_task

# 객체 스토리지(boto) 연결 오류는 내장 ConnectionError 를 상속하지 않으므로 따로 지정한다
_RETRY = {
    "autoretry_for": (ConnectionError, TimeoutError, EndpointConnectionError, ConnectTimeoutError),
    "retry_backoff": True,
    "max_retries": 3,
}


def _run(name: str, **kwargs: Any) -> None:
    async def main() -> None:
        s = get_settings()
        engine = create_async_engine(s.database_url, poolclass=NullPool)
        from redis.asyncio import Redis

        redis_cache: Any = Redis.from_url(s.redis_url)  # 역지오코딩 캐시 (Cache 프로토콜 충족)
        vectors = get_vector_store()
        await vectors.ensure_collections(s.embedding_dim)
        deps = WorkerDeps(
            sessionmaker=async_sessionmaker(engine, expire_on_commit=False),
            llm=get_llm_registry(),
            storage=get_storage(),
            vectors=vectors,
            geocoder=Geocoder(s.kakao_rest_api_key, s.nominatim_user_agent, cache=redis_cache),
            enqueue=enqueue,
        )
        try:
            await run_task(name, deps, kwargs)
        finally:
            await engine.dispose()
            if redis_cache is not None:
                await redis_cache.aclose()

    asyncio.run(main())


class UploadTask(Task):  # type: ignore[misc]
    """업로드 분석 태스크 — 재시도까지 모두 실패하면 업로드를 '실패'로 표시한다."""

    def on_failure(self, exc: BaseException, task_id: str, args: Any, kwargs: Any, einfo: Any) -> None:
        upload_id = (kwargs or {}).get("upload_id")
        if upload_id is not None:
            _run("mark_upload_failed", upload_id=upload_id)


@celery_app.task(name="app.workers.tasks.parse_chat_upload", base=UploadTask, **_RETRY)
def parse_chat_upload(upload_id: int) -> None:
    _run("parse_chat_upload", upload_id=upload_id)


@celery_app.task(name="app.workers.tasks.ingest_chat_messages", base=UploadTask, **_RETRY)
def ingest_chat_messages(upload_id: int) -> None:
    _run("ingest_chat_messages", upload_id=upload_id)


@celery_app.task(name="app.workers.tasks.build_persona", **_RETRY)
def build_persona(space_id: int) -> None:
    _run("build_persona", space_id=space_id)


@celery_app.task(name="app.workers.tasks.relink_threads", **_RETRY)
def relink_threads(space_id: int) -> None:
    _run("relink_threads", space_id=space_id)


@celery_app.task(name="app.workers.tasks.process_photo_upload", base=UploadTask, **_RETRY)
def process_photo_upload(upload_id: int) -> None:
    _run("process_photo_upload", upload_id=upload_id)


@celery_app.task(name="app.workers.tasks.rebuild_events", **_RETRY)
def rebuild_events(space_id: int) -> None:
    _run("rebuild_events", space_id=space_id)


@celery_app.task(name="app.workers.tasks.index_photo_contents", **_RETRY)
def index_photo_contents(space_id: int) -> None:
    _run("index_photo_contents", space_id=space_id)


@celery_app.task(name="app.workers.tasks.title_chat_session", **_RETRY)
def title_chat_session(session_id: int) -> None:
    _run("title_chat_session", session_id=session_id)


@celery_app.task(name="app.workers.tasks.purge_space", **_RETRY)
def purge_space(request_id: int) -> None:
    _run("purge_space", request_id=request_id)


@celery_app.task(name="app.workers.tasks.process_deletion_requests")
def process_deletion_requests() -> None:
    _run("process_deletion_requests")
