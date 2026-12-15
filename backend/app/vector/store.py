"""벡터 검색 래퍼. 모든 검색/삭제는 space_id 필터가 필수다 (CLAUDE.md 4.1 Tenant Isolation)."""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol

CHAT_CHUNKS = "chat_chunks"
MEMORY_EVENTS = "memory_events"
PHOTO_CONTENTS = "photo_contents"  # 로컬 CLIP 사진 벡터 (차원이 텍스트 임베딩과 다름)
PHOTO_CAPTIONS = "photo_captions"  # (Opt-in) 사진 장면 설명의 텍스트 임베딩
_NS = uuid.UUID("6f1c2a52-8a0e-4b8e-9d55-1b7f8c1f0a11")


def point_id(*parts: object) -> str:
    """결정적 UUID → 재인덱싱 시 upsert로 덮어써 멱등성 보장."""
    return str(uuid.uuid5(_NS, ":".join(map(str, parts))))


@dataclass
class VectorPoint:
    id: str
    vector: list[float]
    payload: dict[str, Any]


@dataclass
class VectorHit:
    id: str
    score: float
    payload: dict[str, Any] = field(default_factory=dict)


class VectorStore(Protocol):
    async def ensure_collections(self, dim: int) -> None: ...
    async def ensure_collection(self, name: str, dim: int) -> None: ...
    async def upsert(self, collection: str, points: list[VectorPoint]) -> None: ...
    async def search(
        self, collection: str, space_id: int, vector: list[float], limit: int = 5
    ) -> list[VectorHit]: ...
    async def delete_by(self, collection: str, space_id: int, **match: Any) -> None: ...


class QdrantVectorStore:
    def __init__(self, url: str) -> None:
        from qdrant_client import AsyncQdrantClient

        self.client = AsyncQdrantClient(url=url)

    async def ensure_collections(self, dim: int) -> None:

        for name in (CHAT_CHUNKS, MEMORY_EVENTS, PHOTO_CAPTIONS):
            await self.ensure_collection(name, dim)

    async def ensure_collection(self, name: str, dim: int) -> None:
        from qdrant_client import models as qm

        if not await self.client.collection_exists(name):
            await self.client.create_collection(
                name, vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE)
            )
            await self.client.create_payload_index(name, "space_id", qm.PayloadSchemaType.INTEGER)

    async def upsert(self, collection: str, points: list[VectorPoint]) -> None:
        from qdrant_client import models as qm

        if not points:
            return
        for p in points:
            assert "space_id" in p.payload, "space_id payload is required"
        await self.client.upsert(
            collection, [qm.PointStruct(id=p.id, vector=p.vector, payload=p.payload) for p in points]
        )

    def _filter(self, space_id: int, **match: Any) -> Any:
        from qdrant_client import models as qm

        must = [qm.FieldCondition(key="space_id", match=qm.MatchValue(value=space_id))]
        must += [qm.FieldCondition(key=k, match=qm.MatchValue(value=v)) for k, v in match.items()]
        return qm.Filter(must=must)

    async def search(
        self, collection: str, space_id: int, vector: list[float], limit: int = 5
    ) -> list[VectorHit]:
        res = await self.client.query_points(
            collection, query=vector, query_filter=self._filter(space_id), limit=limit, with_payload=True
        )
        return [VectorHit(str(p.id), p.score, dict(p.payload or {})) for p in res.points]

    async def delete_by(self, collection: str, space_id: int, **match: Any) -> None:
        from qdrant_client import models as qm

        if not await self.client.collection_exists(collection):
            return  # 한 번도 만들어지지 않은 컬렉션 (예: 사진 내용 분석을 끈 환경)
        await self.client.delete(
            collection, points_selector=qm.FilterSelector(filter=self._filter(space_id, **match))
        )


class InMemoryVectorStore:
    """테스트/로컬용."""

    def __init__(self) -> None:
        self.data: dict[str, dict[str, VectorPoint]] = {CHAT_CHUNKS: {}, MEMORY_EVENTS: {}}

    async def ensure_collections(self, dim: int) -> None:
        return None

    async def ensure_collection(self, name: str, dim: int) -> None:
        self.data.setdefault(name, {})

    async def upsert(self, collection: str, points: list[VectorPoint]) -> None:
        for p in points:
            assert "space_id" in p.payload
            self.data.setdefault(collection, {})[p.id] = p

    async def search(
        self, collection: str, space_id: int, vector: list[float], limit: int = 5
    ) -> list[VectorHit]:
        def cos(a: list[float], b: list[float]) -> float:
            na = math.sqrt(sum(x * x for x in a)) or 1.0
            nb = math.sqrt(sum(x * x for x in b)) or 1.0
            return sum(x * y for x, y in zip(a, b, strict=False)) / (na * nb)

        hits = [
            VectorHit(p.id, cos(vector, p.vector), p.payload)
            for p in self.data.get(collection, {}).values()
            if p.payload.get("space_id") == space_id
        ]
        return sorted(hits, key=lambda h: h.score, reverse=True)[:limit]

    async def delete_by(self, collection: str, space_id: int, **match: Any) -> None:
        coll = self.data.get(collection, {})
        for pid in [
            pid
            for pid, p in coll.items()
            if p.payload.get("space_id") == space_id and all(p.payload.get(k) == v for k, v in match.items())
        ]:
            del coll[pid]


_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    global _store
    if _store is None:
        from app.core.config import get_settings

        _store = QdrantVectorStore(get_settings().qdrant_url)
    return _store


def set_vector_store(store: VectorStore) -> None:
    global _store
    _store = store
