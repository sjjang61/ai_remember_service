from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.db.models import PersonaExample, PersonaProfile
from app.schemas.persona import PersonaExampleRead, PersonaRead, PersonaUpdate
from app.services.persona.analyzer import effective_profile


async def _get(db: AsyncSession, space_id: int) -> PersonaProfile:
    p = (
        await db.execute(select(PersonaProfile).where(PersonaProfile.space_id == space_id))
    ).scalar_one_or_none()
    if p is None:
        raise NotFoundError(
            "아직 말투 분석이 끝나지 않았어요. 대화 기록을 올리고 화자를 지정해 주세요.",
            code="PERSONA_NOT_READY",
        )
    return p


async def read_persona(db: AsyncSession, space_id: int) -> PersonaRead:
    p = await _get(db, space_id)
    removed = set((p.user_edited_json or {}).get("removed_example_ids", []))
    examples = (
        await db.execute(
            select(PersonaExample).where(PersonaExample.space_id == space_id).order_by(PersonaExample.id)
        )
    ).scalars()
    eff = effective_profile(p)
    eff.pop("_stats", None)
    return PersonaRead(
        version=p.version,
        stats=p.stats_json,
        profile=p.profile_json,
        user_edited=p.user_edited_json,
        effective=eff,
        analyzed_at=p.analyzed_at,
        examples=[
            PersonaExampleRead(
                id=e.id,
                context_text=e.context_text,
                response_text=e.response_text,
                situation_tag=e.situation_tag,
            )
            for e in examples
            if e.id not in removed
        ],
    )


async def update_persona(db: AsyncSession, space_id: int, body: PersonaUpdate) -> PersonaRead:
    p = await _get(db, space_id)
    edited = dict(p.user_edited_json or {})
    for k, v in body.model_dump(exclude_unset=True).items():
        if k == "removed_example_ids" and v is not None:
            edited[k] = sorted(set(edited.get(k, [])) | set(v))
        else:
            edited[k] = v
    p.user_edited_json = edited
    await db.commit()
    return await read_persona(db, space_id)
