"""사진 내용 임베딩 (CLAUDE.md 8.3-4) — 로컬 다국어 CLIP. 사진도 한국어 문장도 같은 벡터 공간에 놓인다.

- 사진은 Worker에서만 인코딩한다 (이미지 모델). API 서버는 짧은 질의 문장만 인코딩한다 (텍스트 모델).
- 외부로 아무것도 보내지 않는다. 모델 가중치는 최초 사용 시 내려받아 로컬 캐시에 둔다.
- 설정으로 꺼져 있거나 라이브러리를 쓸 수 없으면 get_image_encoder()가 None을 돌려주고,
  호출 측은 사진 내용 검색 없이 동작한다.
"""

from __future__ import annotations

import asyncio
import importlib.util
import io
import threading
from typing import Any, Protocol

from app.core.logging import get_logger

log = get_logger(__name__)


# 사진마다 "아무 사진"에 대한 기본 점수가 다르다 (CLIP 보정). 질의 점수가 이 기본 점수보다 높아야 관련 있다고 본다.
BASELINE_TEXT = "사진"


class ImageTextEncoder(Protocol):
    name: str
    dim: int

    def embed_images(self, images: list[bytes]) -> list[list[float]]: ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]: ...


class ClipEncoder:
    """sentence-transformers CLIP. 모델은 실제로 쓰는 쪽만 지연 로드한다 (API는 텍스트 모델만)."""

    dim = 512

    def __init__(self, image_model: str, text_model: str) -> None:
        self.name = f"{image_model}|{text_model}"
        self._image_name = image_model
        self._text_name = text_model
        self._image_model: Any = None
        self._text_model: Any = None
        self._lock = threading.Lock()

    def _load(self, which: str) -> Any:
        with self._lock:
            from sentence_transformers import SentenceTransformer

            if which == "image":
                if self._image_model is None:
                    self._image_model = SentenceTransformer(self._image_name, device="cpu")
                return self._image_model
            if self._text_model is None:
                self._text_model = SentenceTransformer(self._text_name, device="cpu")
            return self._text_model

    def embed_images(self, images: list[bytes]) -> list[list[float]]:
        from PIL import Image

        model = self._load("image")
        pil = [Image.open(io.BytesIO(b)).convert("RGB") for b in images]
        vecs = model.encode(pil, batch_size=16, normalize_embeddings=True, show_progress_bar=False)
        return [[float(x) for x in v] for v in vecs]

    @property
    def text_ready(self) -> bool:
        return self._text_model is not None

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        model = self._load("text")
        vecs = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [[float(x) for x in v] for v in vecs]


async def aembed_texts(encoder: ImageTextEncoder, texts: list[str]) -> list[list[float]]:
    return await asyncio.to_thread(encoder.embed_texts, texts)


async def aembed_images(encoder: ImageTextEncoder, images: list[bytes]) -> list[list[float]]:
    return await asyncio.to_thread(encoder.embed_images, images)


_encoder: ImageTextEncoder | None = None
_resolved = False


def get_image_encoder() -> ImageTextEncoder | None:
    global _encoder, _resolved
    if _resolved:
        return _encoder
    from app.core.config import get_settings

    s = get_settings()
    _resolved = True
    if not s.photo_content_enabled:
        return None
    # 설치 여부만 확인한다 — 실제 import(torch 포함)는 수십 초~수 분 걸리므로 여기서 하면
    # API 서버의 이벤트 루프가 그동안 멈춘다. 무거운 import·모델 로드는 _load()에서 스레드로만 한다.
    if importlib.util.find_spec("sentence_transformers") is None:
        log.warning("vision.encoder_unavailable", reason="sentence-transformers not installed")
        return None
    _encoder = ClipEncoder(s.clip_image_model, s.clip_text_model)
    return _encoder


def set_image_encoder(encoder: ImageTextEncoder | None) -> None:
    """테스트용 교체 (None이면 사진 내용 분석 끔)."""
    global _encoder, _resolved
    _encoder, _resolved = encoder, True
