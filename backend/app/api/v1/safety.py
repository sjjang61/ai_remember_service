from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.services.safety.crisis import CRISIS_MESSAGE, CRISIS_RESOURCES, GRIEF_COUNSELING_NOTICE

router = APIRouter(prefix="/safety", tags=["safety"])


@router.get("/resources")
async def resources() -> dict[str, Any]:
    """'도움 받기' 버튼용 — 로그인 없이도 항상 접근 가능."""
    return {"message": CRISIS_MESSAGE, "counseling": GRIEF_COUNSELING_NOTICE, "resources": CRISIS_RESOURCES}
