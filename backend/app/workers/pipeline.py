"""Worker 파이프라인 — 태스크 이름 → 비동기 실행 함수. Celery 태스크와 테스트 인라인 실행이 공유한다."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ingest.photo.geocode import Geocoder
from app.llm.registry import LLMRegistry
from app.storage.s3 import ObjectStorage
from app.vector.store import VectorStore


@dataclass
class WorkerDeps:
    sessionmaker: async_sessionmaker[AsyncSession]
    llm: LLMRegistry
    storage: ObjectStorage
    vectors: VectorStore
    geocoder: Geocoder | None
    enqueue: Callable[..., None]


async def run_task(name: str, deps: WorkerDeps, kwargs: dict[str, Any]) -> None:
    from app.services.chat.titles import generate_title
    from app.services.chat_ingest import ingest_chat_messages, parse_chat_upload
    from app.services.deletion import process_pending_deletions, purge_space
    from app.services.memory.events import rebuild_events, relink_threads
    from app.services.memory.photo_contents import index_photo_contents
    from app.services.memory.photo_pipeline import process_photo_upload
    from app.services.persona.analyzer import build_persona
    from app.services.uploads import mark_failed
    from app.vision.encoder import get_image_encoder

    async with deps.sessionmaker() as db:
        if name == "parse_chat_upload":
            await parse_chat_upload(db, deps.storage, kwargs["upload_id"])
        elif name == "ingest_chat_messages":
            space_id = await ingest_chat_messages(
                db, deps.storage, deps.llm, deps.vectors, kwargs["upload_id"]
            )
            if space_id is not None:
                deps.enqueue("build_persona", space_id=space_id)
                deps.enqueue("relink_threads", space_id=space_id)
        elif name == "build_persona":
            await build_persona(db, deps.llm, kwargs["space_id"])
        elif name == "relink_threads":
            await relink_threads(db, kwargs["space_id"])
        elif name == "process_photo_upload":
            space_id = await process_photo_upload(db, deps.storage, deps.geocoder, kwargs["upload_id"])
            if space_id is not None:
                deps.enqueue("rebuild_events", space_id=space_id)
                deps.enqueue("index_photo_contents", space_id=space_id)
        elif name == "rebuild_events":
            await rebuild_events(db, deps.llm, deps.vectors, kwargs["space_id"])
        elif name == "index_photo_contents":
            await index_photo_contents(
                db, deps.storage, deps.llm, deps.vectors, get_image_encoder(), kwargs["space_id"]
            )
        elif name == "title_chat_session":
            await generate_title(db, deps.llm, kwargs["session_id"])
        elif name == "purge_space":
            await purge_space(db, deps.storage, deps.vectors, kwargs["request_id"])
        elif name == "mark_upload_failed":
            await mark_failed(db, kwargs["upload_id"])
        elif name == "process_deletion_requests":
            await process_pending_deletions(db, deps.storage, deps.vectors)
        else:
            raise ValueError(f"unknown task {name}")


TaskRunner = Callable[[str, dict[str, Any]], Awaitable[None]]
