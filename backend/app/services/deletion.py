"""데이터 주권: Hard Delete (CLAUDE.md 2.2, 2.7, 13).

- 소유자(owner) 삭제 요청 → 공간을 즉시 'deleting'으로 전환(모든 접근 차단) 후 워커가 완전 파기.
- 공동 관리자(editor/viewer)의 삭제 요청 → 'awaiting_owner' 로 기록, 소유자가 확인 후 삭제.
- 파기 대상: MySQL 전 테이블, Qdrant 벡터, S3 객체, Redis 역지오코딩 캐시(해당 공간에서만 쓰인 좌표).
- 백업은 운영 정책상 30일 보존 후 자동 만료 → 요청 후 30일 내 백업 포함 완전 파기.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.base import utcnow
from app.db.models import (
    ChatParticipant,
    ChatSession,
    ChatSessionSummary,
    ChatTurn,
    ConversationThread,
    CrisisEvent,
    DeletionRequest,
    EventCompanion,
    EventPhoto,
    EventThread,
    FaceEmbedding,
    FarewellLetter,
    LLMSetting,
    MemoryEvent,
    MemorySpace,
    Message,
    Person,
    PersonaExample,
    PersonaProfile,
    Photo,
    Place,
    SpaceMember,
    Upload,
    UsageDaily,
    User,
    UserLifeUpdate,
)
from app.services.access import audit
from app.storage.s3 import ObjectStorage, space_prefix
from app.vector.store import CHAT_CHUNKS, MEMORY_EVENTS, PHOTO_CAPTIONS, PHOTO_CONTENTS, VectorStore
from app.workers.dispatch import enqueue

log = get_logger(__name__)
BACKUP_RETENTION = timedelta(days=30)


async def request_deletion(db: AsyncSession, space: MemorySpace, user_id: int, role: str) -> DeletionRequest:
    if role == "owner":
        space.status = "deleting"
        req = DeletionRequest(
            space_id=space.id, requested_by=user_id, status="pending", scheduled_purge_at=utcnow()
        )
        db.add(req)
        audit(db, user_id, "space.delete_requested", "memory_space", space.id, by_owner=True)
        await db.commit()
        enqueue("purge_space", request_id=req.id)
        return req
    existing = (
        await db.execute(
            select(DeletionRequest).where(
                DeletionRequest.space_id == space.id,
                DeletionRequest.requested_by == user_id,
                DeletionRequest.status == "awaiting_owner",
            )
        )
    ).scalar_one_or_none()
    if existing:
        return existing
    req = DeletionRequest(space_id=space.id, requested_by=user_id, status="awaiting_owner")
    db.add(req)
    audit(db, user_id, "space.delete_requested", "memory_space", space.id, by_owner=False)
    await db.commit()
    return req


async def _purge_rows(db: AsyncSession, space_id: int) -> list[tuple[float, float]]:
    session_ids = select(ChatSession.id).where(ChatSession.space_id == space_id)
    event_ids = select(MemoryEvent.id).where(MemoryEvent.space_id == space_id)
    place_ids = select(Photo.place_id).where(Photo.space_id == space_id, Photo.place_id.is_not(None))
    place_ids_list = list((await db.execute(place_ids)).scalars())

    await db.execute(delete(CrisisEvent).where(CrisisEvent.space_id == space_id))
    await db.execute(delete(ChatTurn).where(ChatTurn.session_id.in_(session_ids)))
    await db.execute(delete(ChatSessionSummary).where(ChatSessionSummary.session_id.in_(session_ids)))
    await db.execute(delete(ChatSession).where(ChatSession.space_id == space_id))
    await db.execute(delete(UserLifeUpdate).where(UserLifeUpdate.space_id == space_id))
    await db.execute(delete(FarewellLetter).where(FarewellLetter.space_id == space_id))
    await db.execute(delete(EventCompanion).where(EventCompanion.event_id.in_(event_ids)))
    await db.execute(delete(EventThread).where(EventThread.event_id.in_(event_ids)))
    await db.execute(delete(EventPhoto).where(EventPhoto.event_id.in_(event_ids)))
    await db.execute(delete(MemoryEvent).where(MemoryEvent.space_id == space_id))
    await db.execute(delete(FaceEmbedding).where(FaceEmbedding.space_id == space_id))
    await db.execute(delete(Person).where(Person.space_id == space_id))
    await db.execute(delete(Photo).where(Photo.space_id == space_id))
    await db.execute(delete(Message).where(Message.space_id == space_id))
    await db.execute(delete(ConversationThread).where(ConversationThread.space_id == space_id))
    await db.execute(delete(ChatParticipant).where(ChatParticipant.space_id == space_id))
    await db.execute(delete(Upload).where(Upload.space_id == space_id))
    await db.execute(delete(PersonaExample).where(PersonaExample.space_id == space_id))
    await db.execute(delete(PersonaProfile).where(PersonaProfile.space_id == space_id))
    await db.execute(delete(LLMSetting).where(LLMSetting.scope == "space", LLMSetting.scope_id == space_id))
    await db.execute(delete(SpaceMember).where(SpaceMember.space_id == space_id))
    await db.execute(delete(MemorySpace).where(MemorySpace.id == space_id))

    # 다른 공간에서 참조하지 않는 장소 캐시(좌표)도 파기
    orphan: list[tuple[float, float]] = []
    for pid in set(place_ids_list):
        still_used = (
            await db.execute(select(func.count()).select_from(Photo).where(Photo.place_id == pid))
        ).scalar()
        still_used = (still_used or 0) + (
            (
                await db.execute(
                    select(func.count()).select_from(MemoryEvent).where(MemoryEvent.place_id == pid)
                )
            ).scalar()
            or 0
        )
        if not still_used:
            pl = await db.get(Place, pid)
            if pl:
                orphan.append((pl.lat_r, pl.lng_r))
                await db.delete(pl)
    return orphan


async def _purge_redis_geocache(coords: list[tuple[float, float]]) -> None:
    if not coords:
        return
    try:
        from redis.asyncio import Redis

        from app.core.config import get_settings

        r = Redis.from_url(get_settings().redis_url)
        try:
            await r.delete(*[f"dasi_uri:geo:{lat:.4f}:{lng:.4f}" for lat, lng in coords])
        finally:
            await r.aclose()
    except Exception as exc:  # Redis 미가동(테스트 등) 시에도 DB/S3 파기는 진행
        log.warning("deletion.redis_purge_failed", error=type(exc).__name__)


async def purge_space(
    db: AsyncSession, storage: ObjectStorage, vectors: VectorStore, request_id: int
) -> None:
    req = await db.get(DeletionRequest, request_id)
    if req is None or req.status in ("done",):
        return
    req.status = "processing"
    await db.commit()
    space_id = req.space_id
    try:
        await vectors.delete_by(CHAT_CHUNKS, space_id)
        await vectors.delete_by(MEMORY_EVENTS, space_id)
        await vectors.delete_by(PHOTO_CONTENTS, space_id)
        await vectors.delete_by(PHOTO_CAPTIONS, space_id)
        removed = await storage.delete_prefix(space_prefix(space_id))
        orphan = await _purge_rows(db, space_id)
        await _purge_redis_geocache(orphan)
        req.status = "done"
        req.completed_at = utcnow()
        audit(db, req.requested_by, "space.purged", "memory_space", space_id, objects_removed=removed)
        # 같은 공간에 대한 다른 대기 요청도 완료 처리
        await db.execute(
            update(DeletionRequest)
            .where(DeletionRequest.space_id == space_id, DeletionRequest.id != req.id)
            .values(status="done", completed_at=utcnow())
        )
        await db.commit()
        log.info("deletion.space_purged", space_id=space_id, request_id=request_id)
    except Exception:
        await db.rollback()
        req = await db.get(DeletionRequest, request_id)
        if req:
            req.status = "failed"
            await db.commit()
        raise


async def process_pending_deletions(db: AsyncSession, storage: ObjectStorage, vectors: VectorStore) -> None:
    """주기 실행: 실패/누락된 파기 요청 재처리."""
    ids = list(
        (
            await db.execute(
                select(DeletionRequest.id).where(
                    DeletionRequest.status.in_(("pending", "failed")),
                    DeletionRequest.scheduled_purge_at <= utcnow(),
                )
            )
        ).scalars()
    )
    for rid in ids:
        await purge_space(db, storage, vectors, rid)


async def delete_account(db: AsyncSession, user: User) -> list[int]:
    """회원 탈퇴: 소유 공간은 파기 요청, 다른 공간의 내 대화는 삭제, 계정 정보는 비식별화."""
    owned = list(
        (
            await db.execute(
                select(MemorySpace)
                .join(SpaceMember, SpaceMember.space_id == MemorySpace.id)
                .where(SpaceMember.user_id == user.id, SpaceMember.role == "owner")
            )
        ).scalars()
    )
    req_ids: list[int] = []
    for sp in owned:
        req_ids.append((await request_deletion(db, sp, user.id, "owner")).id)

    my_sessions = select(ChatSession.id).where(ChatSession.user_id == user.id)
    await db.execute(delete(CrisisEvent).where(CrisisEvent.user_id == user.id))
    await db.execute(delete(ChatTurn).where(ChatTurn.session_id.in_(my_sessions)))
    await db.execute(delete(ChatSessionSummary).where(ChatSessionSummary.session_id.in_(my_sessions)))
    await db.execute(delete(ChatSession).where(ChatSession.user_id == user.id))
    await db.execute(delete(UserLifeUpdate).where(UserLifeUpdate.user_id == user.id))
    await db.execute(delete(FarewellLetter).where(FarewellLetter.user_id == user.id))
    await db.execute(delete(UsageDaily).where(UsageDaily.user_id == user.id))
    await db.execute(delete(SpaceMember).where(SpaceMember.user_id == user.id, SpaceMember.role != "owner"))
    user.email = f"deleted-{user.id}@deleted.local"
    user.nickname = "탈퇴한 사용자"
    user.password_hash = None
    user.oauth_provider = user.oauth_sub = None
    user.birth_year = None
    user.status = "deleted"
    user.deleted_at = utcnow()
    audit(db, user.id, "user.deleted", "user", user.id)
    await db.commit()
    return req_ids
