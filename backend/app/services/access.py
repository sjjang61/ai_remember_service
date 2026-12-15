"""space_members 기반 권한 검사. 모든 조회는 space_id + 권한 검사를 먼저 수행한다 (CLAUDE.md 10, 13).

권한이 없으면 공간의 존재 여부를 노출하지 않도록 404를 반환한다.
"""

from __future__ import annotations

from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, NotFoundError
from app.db.models import AuditLog, MemorySpace, SpaceMember

Role = Literal["viewer", "editor", "owner"]
_RANK: dict[str, int] = {"viewer": 0, "editor": 1, "owner": 2}


async def get_space_for(
    db: AsyncSession,
    user_id: int,
    space_id: int,
    min_role: Role = "viewer",
    *,
    allow_archived: bool = True,
) -> tuple[MemorySpace, str]:
    row = (
        await db.execute(
            select(MemorySpace, SpaceMember.role)
            .join(SpaceMember, SpaceMember.space_id == MemorySpace.id)
            .where(
                MemorySpace.id == space_id,
                SpaceMember.user_id == user_id,
                MemorySpace.deleted_at.is_(None),
            )
        )
    ).first()
    if row is None:
        raise NotFoundError("메모리 공간을 찾을 수 없습니다.", code="SPACE_NOT_FOUND")
    space, role = row
    if space.status == "deleting":
        raise NotFoundError("삭제 처리 중인 공간입니다.", code="SPACE_NOT_FOUND")
    if _RANK[role] < _RANK[min_role]:
        raise ForbiddenError("이 작업을 할 권한이 없습니다.", code="SPACE_FORBIDDEN")
    if not allow_archived and space.status == "archived":
        raise ForbiddenError("추모 보관된 공간은 읽기 전용입니다.", code="SPACE_ARCHIVED")
    return space, role


def audit(
    db: AsyncSession,
    actor_user_id: int | None,
    action: str,
    target_type: str,
    target_id: int | None,
    ip: str | None = None,
    **meta: Any,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            ip=ip,
            meta_json=meta,
        )
    )
