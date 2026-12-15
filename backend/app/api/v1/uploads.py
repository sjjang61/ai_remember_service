from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Response
from sqlalchemy import func, select

from app.core.deps import DB, CurrentUser, Storage
from app.db.models import MemoryEvent, Message, PersonaProfile, Photo, Upload
from app.schemas.upload import (
    AnalysisRead,
    ParticipantRead,
    ParticipantsUpdate,
    PresignCreate,
    PresignRead,
    UploadRead,
)
from app.services import uploads as svc
from app.services.access import get_space_for

router = APIRouter(prefix="/spaces/{space_id}", tags=["uploads"])


@router.post("/uploads/presign", response_model=PresignRead)
async def presign(
    space_id: int, body: PresignCreate, user: CurrentUser, db: DB, storage: Storage
) -> PresignRead:
    await get_space_for(db, user.id, space_id, "editor", allow_archived=False)
    return await svc.presign(db, storage, space_id, user.id, body)


@router.post("/uploads/{upload_id}/complete", response_model=UploadRead)
async def complete(space_id: int, upload_id: int, user: CurrentUser, db: DB, storage: Storage) -> Upload:
    await get_space_for(db, user.id, space_id, "editor", allow_archived=False)
    return await svc.complete(db, storage, space_id, upload_id)


@router.delete("/uploads/{upload_id}", status_code=204)
async def cancel(space_id: int, upload_id: int, user: CurrentUser, db: DB, storage: Storage) -> Response:
    """대기 중·실패한 업로드 취소 (분석이 시작된 자료는 409)."""
    await get_space_for(db, user.id, space_id, "editor", allow_archived=False)
    await svc.cancel(db, storage, space_id, upload_id, user.id)
    return Response(status_code=204)


@router.get("/uploads", response_model=list[UploadRead])
async def list_uploads(space_id: int, user: CurrentUser, db: DB) -> list[Upload]:
    await get_space_for(db, user.id, space_id)
    return list(
        (
            await db.execute(select(Upload).where(Upload.space_id == space_id).order_by(Upload.id.desc()))
        ).scalars()
    )


@router.get("/uploads/{upload_id}", response_model=UploadRead)
async def get_upload(space_id: int, upload_id: int, user: CurrentUser, db: DB) -> Upload:
    await get_space_for(db, user.id, space_id)
    return await svc.get_upload(db, space_id, upload_id)


@router.get("/participants", response_model=list[ParticipantRead])
async def participants(
    space_id: int, user: CurrentUser, db: DB, storage: Storage, upload_id: int | None = None
) -> list[ParticipantRead]:
    await get_space_for(db, user.id, space_id, "editor")
    rows = await svc.participants_with_preview(db, storage, space_id, upload_id)
    return [
        ParticipantRead.model_validate(p, from_attributes=True).model_copy(update={"preview": prev})
        for p, prev in rows
    ]


@router.put("/participants", status_code=202)
async def save_participants(space_id: int, body: ParticipantsUpdate, user: CurrentUser, db: DB) -> Response:
    await get_space_for(db, user.id, space_id, "editor", allow_archived=False)
    await svc.save_mapping(
        db, space_id, body.upload_id, {m.participant_id: m.mapped_role for m in body.mappings}
    )
    return Response(status_code=202)


@router.get("/analysis", response_model=AnalysisRead)
async def analysis(space_id: int, user: CurrentUser, db: DB) -> AnalysisRead:
    await get_space_for(db, user.id, space_id)
    uploads = list(
        (
            await db.execute(select(Upload).where(Upload.space_id == space_id).order_by(Upload.id.desc()))
        ).scalars()
    )

    async def count(model: Any) -> int:
        return (
            await db.execute(select(func.count()).select_from(model).where(model.space_id == space_id))
        ).scalar() or 0

    persona = (await db.execute(select(PersonaProfile.id).where(PersonaProfile.space_id == space_id))).first()
    return AnalysisRead(
        uploads=[UploadRead.model_validate(u) for u in uploads],
        message_count=await count(Message),
        photo_count=await count(Photo),
        event_count=await count(MemoryEvent),
        persona_ready=persona is not None,
        needs_mapping=[u.id for u in uploads if u.status == "needs_mapping"],
    )
