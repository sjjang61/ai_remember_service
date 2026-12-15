"""FastAPI 앱 엔트리."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import admin, auth, chat, me, memories, persona, safety, spaces, uploads
from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging, get_logger

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    from app.db.session import get_sessionmaker
    from app.llm.registry import get_llm_registry
    from app.services.llm_settings import load_into_registry

    try:
        async with get_sessionmaker()() as db:
            await load_into_registry(db, get_llm_registry())
    except Exception as exc:  # DB 미기동 시에도 앱은 뜨도록
        log.warning("startup.llm_settings_not_loaded", error=type(exc).__name__)
    try:
        from app.vector.store import get_vector_store

        await get_vector_store().ensure_collections(get_settings().embedding_dim)
    except Exception as exc:
        log.warning("startup.vector_store_unavailable", error=type(exc).__name__)
    try:
        from app.storage.s3 import S3Storage, get_storage

        storage = get_storage()
        if isinstance(storage, S3Storage):
            await asyncio.to_thread(storage.ensure_bucket)  # boto3는 동기 API
    except Exception as exc:
        log.warning("startup.object_storage_unavailable", error=type(exc).__name__)
    warmup = _warm_photo_encoder()
    yield
    if warmup is not None:
        warmup.cancel()


def _warm_photo_encoder() -> asyncio.Task[None] | None:
    """사진 내용 검색용 텍스트 모델을 백그라운드에서 미리 올린다 (최초 실행 시 내려받기 포함).
    준비되기 전의 대화는 사진 내용 검색 없이 진행된다 — 대화를 막지 않는다."""
    from app.vision.encoder import BASELINE_TEXT, aembed_texts, get_image_encoder

    encoder = get_image_encoder()
    if encoder is None:
        return None

    async def run() -> None:
        try:
            await aembed_texts(encoder, [BASELINE_TEXT])
            log.info("startup.photo_encoder_ready")
        except Exception as exc:
            log.warning("startup.photo_encoder_unavailable", error=type(exc).__name__)

    return asyncio.create_task(run())


def create_app(*, with_lifespan: bool = True) -> FastAPI:
    configure_logging()
    s = get_settings()
    app = FastAPI(
        title="다시, 우리 API",
        version="0.1.0",
        lifespan=lifespan if with_lifespan else None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    v1 = APIRouter(prefix="/api/v1")
    for r in (auth, me, spaces, uploads, persona, memories, chat, safety, admin):
        v1.include_router(r.router)
    app.include_router(v1)

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
