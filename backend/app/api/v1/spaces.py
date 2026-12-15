from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core.deps import DB, CurrentUser, Storage
from app.schemas.space import (
    DeletionRead,
    FarewellCreate,
    FarewellRead,
    MemberCreate,
    MemberRead,
    SpaceCreate,
    SpaceRead,
    SpaceUpdate,
)
from app.services import spaces as svc
from app.services.access import get_space_for
from app.services.deletion import request_deletion
from app.storage.s3 import PRESIGN_EXPIRES

router = APIRouter(prefix="/spaces", tags=["spaces"])


@router.get("", response_model=list[SpaceRead])
async def list_spaces(user: CurrentUser, db: DB, storage: Storage) -> list[SpaceRead]:
    return [await svc.to_read(db, storage, s, r) for s, r in await svc.list_spaces(db, user.id)]


@router.post("", response_model=SpaceRead, status_code=201)
async def create_space(body: SpaceCreate, user: CurrentUser, db: DB, storage: Storage) -> SpaceRead:
    space = await svc.create_space(db, user, body)
    return await svc.to_read(db, storage, space, "owner")


@router.get("/{space_id}", response_model=SpaceRead)
async def get_space(space_id: int, user: CurrentUser, db: DB, storage: Storage) -> SpaceRead:
    space, role = await get_space_for(db, user.id, space_id)
    return await svc.to_read(db, storage, space, role)


@router.patch("/{space_id}", response_model=SpaceRead)
async def update_space(
    space_id: int, body: SpaceUpdate, user: CurrentUser, db: DB, storage: Storage
) -> SpaceRead:
    space, role = await get_space_for(db, user.id, space_id, "editor", allow_archived=False)
    space = await svc.update_space(db, space, body, user.id, role)
    return await svc.to_read(db, storage, space, role)


@router.delete("/{space_id}", response_model=DeletionRead, status_code=202)
async def delete_space(space_id: int, user: CurrentUser, db: DB) -> DeletionRead:
    space, role = await get_space_for(db, user.id, space_id)
    req = await request_deletion(db, space, user.id, role)
    msg = (
        "삭제를 시작했어요. 모든 기록·분석 결과·대화가 파기되며, 백업까지 30일 이내에 완전히 지워집니다."
        if role == "owner"
        else "삭제 요청을 남겼어요. 공간을 만든 분이 확인한 뒤 처리됩니다."
    )
    return DeletionRead(id=req.id, status=req.status, scheduled_purge_at=req.scheduled_purge_at, message=msg)


@router.get("/{space_id}/members", response_model=list[MemberRead])
async def list_members(space_id: int, user: CurrentUser, db: DB) -> list[MemberRead]:
    await get_space_for(db, user.id, space_id)
    return [MemberRead(user_id=u, nickname=n, role=r) for u, n, r in await svc.list_members(db, space_id)]


@router.post("/{space_id}/members", response_model=MemberRead, status_code=201)
async def add_member(space_id: int, body: MemberCreate, user: CurrentUser, db: DB) -> MemberRead:
    space, _ = await get_space_for(db, user.id, space_id, "owner", allow_archived=False)
    member = await svc.add_member(db, space, user.id, body.email, body.role)
    return MemberRead(user_id=member.id, nickname=member.nickname, role=body.role)


class ProfileImagePresign(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(pattern=r"^image/(jpeg|png|webp|heic|heif)$")


class ProfileImagePresignRead(BaseModel):
    upload_url: str
    key: str
    headers: dict[str, str]
    expires_in: int


@router.post("/{space_id}/profile-image/presign", response_model=ProfileImagePresignRead)
async def presign_profile_image(
    space_id: int, body: ProfileImagePresign, user: CurrentUser, db: DB, storage: Storage
) -> ProfileImagePresignRead:
    await get_space_for(db, user.id, space_id, "editor", allow_archived=False)
    key = svc.profile_image_key(space_id, body.filename)
    url = await storage.presign_put(key, body.content_type)
    return ProfileImagePresignRead(
        upload_url=url, key=key, headers={"Content-Type": body.content_type}, expires_in=PRESIGN_EXPIRES
    )


@router.post("/{space_id}/farewell", response_model=FarewellRead, status_code=201)
async def save_farewell(space_id: int, body: FarewellCreate, user: CurrentUser, db: DB) -> FarewellRead:
    space, _ = await get_space_for(db, user.id, space_id, "editor", allow_archived=False)
    letter = await svc.save_farewell(db, space, user.id, body.content, body.archive_space)
    return FarewellRead(
        id=letter.id, content=letter.content, created_at=letter.created_at, space_status=space.status
    )


@router.get("/{space_id}/farewell", response_model=list[FarewellRead])
async def list_farewell(space_id: int, user: CurrentUser, db: DB) -> list[FarewellRead]:
    space, _ = await get_space_for(db, user.id, space_id)
    return [
        FarewellRead(id=f.id, content=f.content, created_at=f.created_at, space_status=space.status)
        for f in await svc.list_farewell(db, space_id, user.id)
    ]
