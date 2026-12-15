from __future__ import annotations

from fastapi import APIRouter, Response

from app.core.deps import DB, CurrentUser
from app.schemas.persona import PersonaRead, PersonaUpdate
from app.services.access import get_space_for
from app.services.persona.service import read_persona, update_persona
from app.workers.dispatch import enqueue

router = APIRouter(prefix="/spaces/{space_id}/persona", tags=["persona"])


@router.get("", response_model=PersonaRead)
async def get_persona(space_id: int, user: CurrentUser, db: DB) -> PersonaRead:
    await get_space_for(db, user.id, space_id)
    return await read_persona(db, space_id)


@router.patch("", response_model=PersonaRead)
async def patch_persona(space_id: int, body: PersonaUpdate, user: CurrentUser, db: DB) -> PersonaRead:
    await get_space_for(db, user.id, space_id, "editor", allow_archived=False)
    return await update_persona(db, space_id, body)


@router.post("/reanalyze", status_code=202)
async def reanalyze(space_id: int, user: CurrentUser, db: DB) -> Response:
    await get_space_for(db, user.id, space_id, "editor", allow_archived=False)
    enqueue("build_persona", space_id=space_id)
    return Response(status_code=202)
