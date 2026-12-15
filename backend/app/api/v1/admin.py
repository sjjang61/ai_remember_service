from __future__ import annotations

from fastapi import APIRouter

from app.core.deps import DB, LLM, Admin
from app.schemas.settings import LLMSettingsRead, LLMSettingsUpdate
from app.services import llm_settings as svc
from app.services.access import audit

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/llm-settings", response_model=LLMSettingsRead)
async def get_llm_settings(_: Admin, db: DB, llm: LLM) -> LLMSettingsRead:
    return await svc.read(db, llm)


@router.put("/llm-settings", response_model=LLMSettingsRead)
async def put_llm_settings(body: LLMSettingsUpdate, admin: Admin, db: DB, llm: LLM) -> LLMSettingsRead:
    audit(db, admin.id, "admin.llm_settings_updated", "llm_settings", None, count=len(body.overrides))
    return await svc.replace(db, llm, body.overrides)
