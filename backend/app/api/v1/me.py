from __future__ import annotations

from fastapi import APIRouter, Response

from app.core.deps import DB, CurrentUser
from app.schemas.chat import UsageRead
from app.schemas.settings import MeRead, SettingsRead, SettingsUpdate
from app.services.deletion import delete_account
from app.services.safety import usage

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=MeRead)
async def me(user: CurrentUser) -> MeRead:
    return MeRead(id=user.id, email=user.email, nickname=user.nickname, is_admin=user.is_admin)


def _settings(user: CurrentUser) -> SettingsRead:
    return SettingsRead(
        nickname=user.nickname,
        daily_limit_minutes=user.daily_limit_minutes,
        anniversary_notifications=user.anniversary_notifications,
        font_scale=user.font_scale,
    )


@router.get("/settings", response_model=SettingsRead)
async def get_settings(user: CurrentUser) -> SettingsRead:
    return _settings(user)


@router.put("/settings", response_model=SettingsRead)
async def put_settings(body: SettingsUpdate, user: CurrentUser, db: DB) -> SettingsRead:
    for k, v in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(user, k, v)
    await db.commit()
    return _settings(user)


@router.get("/usage", response_model=UsageRead)
async def get_usage(user: CurrentUser, db: DB) -> UsageRead:
    st = await usage.status(db, user)
    return UsageRead(
        date=st.date.isoformat(), chat_minutes=st.chat_minutes, turn_count=st.turn_count,
        daily_limit_minutes=st.limit, over_limit=st.over_limit, suggest_counseling=st.suggest_counseling,
    )  # fmt: skip


@router.delete("", status_code=204)
async def delete_me(user: CurrentUser, db: DB) -> Response:
    await delete_account(db, user)
    return Response(status_code=204)
