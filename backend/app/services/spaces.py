"""메모리 공간 관리 (F-01), 공동 관리자, 작별 편지/추모 보관 (F-15)."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, ForbiddenError, NotFoundError
from app.db.base import utcnow
from app.db.models import DeletionRequest, FarewellLetter, MemorySpace, SpaceMember, User
from app.schemas.space import CONSENT_VERSION, SpaceCreate, SpaceRead, SpaceUpdate
from app.services.access import audit
from app.services.uploads import safe_filename
from app.storage.s3 import ObjectStorage, space_prefix
from app.workers.dispatch import enqueue


async def to_read(db: AsyncSession, storage: ObjectStorage, space: MemorySpace, role: str) -> SpaceRead:
    pending = 0
    if role == "owner":
        pending = (
            await db.execute(
                select(func.count())
                .select_from(DeletionRequest)
                .where(DeletionRequest.space_id == space.id, DeletionRequest.status == "awaiting_owner")
            )
        ).scalar() or 0
    url = await storage.presign_get(space.profile_image_key) if space.profile_image_key else None
    return SpaceRead.model_validate(space, from_attributes=True).model_copy(
        update={"my_role": role, "profile_image_url": url, "pending_deletion_requests": pending}
    )


async def create_space(db: AsyncSession, user: User, body: SpaceCreate) -> MemorySpace:
    c = body.consent
    if not all((c.own_records_only, c.relation_confirmed, c.no_known_refusal, c.understands_ai)):
        raise AppError("모든 동의 항목을 확인해 주세요.", code="CONSENT_REQUIRED")
    space = MemorySpace(
        owner_user_id=user.id,
        deceased_name=body.deceased_name,
        deceased_nickname=body.deceased_nickname,
        relation=body.relation,
        how_deceased_called_user=body.how_deceased_called_user,
        birth_date=body.birth_date,
        death_date=body.death_date,
        status="active",
        forbidden_topics=[],
        consent_agreed_at=utcnow(),
        consent_version=CONSENT_VERSION,
    )
    db.add(space)
    await db.flush()
    db.add(SpaceMember(space_id=space.id, user_id=user.id, role="owner"))
    audit(db, user.id, "space.created", "memory_space", space.id, consent_version=CONSENT_VERSION)
    await db.commit()
    return space


async def list_spaces(db: AsyncSession, user_id: int) -> list[tuple[MemorySpace, str]]:
    rows = (
        await db.execute(
            select(MemorySpace, SpaceMember.role)
            .join(SpaceMember, SpaceMember.space_id == MemorySpace.id)
            .where(
                SpaceMember.user_id == user_id,
                MemorySpace.deleted_at.is_(None),
                MemorySpace.status != "deleting",
            )
            .order_by(MemorySpace.created_at.desc())
        )
    ).all()
    return [(r[0], r[1]) for r in rows]


async def update_space(
    db: AsyncSession, space: MemorySpace, body: SpaceUpdate, user_id: int, role: str = "owner"
) -> MemorySpace:
    data = body.model_dump(exclude_unset=True)
    if data.get("photo_caption_opt_in") is None:
        data.pop("photo_caption_opt_in", None)
    elif role != "owner":
        # 사진을 외부 AI로 보내는 동의는 공간 관리자만 바꿀 수 있다 (CLAUDE.md 2.3)
        raise ForbiddenError("사진 내용 분석 설정은 공간 관리자만 바꿀 수 있어요.", code="OWNER_ONLY")
    caption_changed = (
        "photo_caption_opt_in" in data and bool(data["photo_caption_opt_in"]) != space.photo_caption_opt_in
    )
    key = data.get("profile_image_key")
    if key is not None and not str(key).startswith(space_prefix(space.id)):
        # 다른 공간의 객체를 프로필로 지정하는 것 방지
        raise AppError("잘못된 이미지 경로입니다.", code="INVALID_IMAGE_KEY")
    if "forbidden_topics" in data and data["forbidden_topics"] is not None:
        data["forbidden_topics"] = [t.strip()[:50] for t in data["forbidden_topics"] if t.strip()]
    for k, v in data.items():
        setattr(space, k, v)
    if space.birth_date and space.death_date and space.birth_date > space.death_date:
        raise AppError("생년월일이 떠나신 날보다 늦을 수 없습니다.", code="VALIDATION_ERROR")
    audit(db, user_id, "space.updated", "memory_space", space.id, fields=sorted(data))
    await db.commit()
    if caption_changed:
        # 켜면 장면 설명 생성, 끄면 기존 설명·벡터 삭제 (Worker, 멱등)
        enqueue("index_photo_contents", space_id=space.id)
    return space


def profile_image_key(space_id: int, filename: str) -> str:
    return f"{space_prefix(space_id)}profile/{uuid.uuid4().hex}_{safe_filename(filename)}"


async def list_members(db: AsyncSession, space_id: int) -> list[tuple[int, str, str]]:
    rows = (
        await db.execute(
            select(User.id, User.nickname, SpaceMember.role)
            .join(SpaceMember, SpaceMember.user_id == User.id)
            .where(SpaceMember.space_id == space_id)
            .order_by(SpaceMember.id)
        )
    ).all()
    return [(r[0], r[1], r[2]) for r in rows]


async def add_member(db: AsyncSession, space: MemorySpace, inviter_id: int, email: str, role: str) -> User:
    user = (
        await db.execute(select(User).where(User.email == email.lower(), User.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if user is None:
        raise NotFoundError(
            "해당 이메일로 가입한 사용자가 없습니다. 먼저 가입을 요청해 주세요.", code="USER_NOT_FOUND"
        )
    exists = (
        await db.execute(
            select(SpaceMember).where(SpaceMember.space_id == space.id, SpaceMember.user_id == user.id)
        )
    ).scalar_one_or_none()
    if exists:
        raise ConflictError("이미 함께하고 있는 가족입니다.", code="MEMBER_EXISTS")
    db.add(SpaceMember(space_id=space.id, user_id=user.id, role=role))
    audit(db, inviter_id, "space.member_added", "memory_space", space.id, member_user_id=user.id, role=role)
    await db.commit()
    return user


async def save_farewell(
    db: AsyncSession, space: MemorySpace, user_id: int, content: str, archive: bool
) -> FarewellLetter:
    letter = FarewellLetter(space_id=space.id, user_id=user_id, content=content)
    db.add(letter)
    if archive:
        space.status = "archived"
        audit(db, user_id, "space.archived", "memory_space", space.id)
    await db.commit()
    return letter


async def list_farewell(db: AsyncSession, space_id: int, user_id: int) -> list[FarewellLetter]:
    return list(
        (
            await db.execute(
                select(FarewellLetter)
                .where(FarewellLetter.space_id == space_id, FarewellLetter.user_id == user_id)
                .order_by(FarewellLetter.id.desc())
            )
        ).scalars()
    )
