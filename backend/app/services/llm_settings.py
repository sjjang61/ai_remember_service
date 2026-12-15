"""LLM 라우팅 설정(DB llm_settings) ↔ 레지스트리 동기화 (F-16, CLAUDE.md 7.4)."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import LLMSetting
from app.llm.registry import LLMRegistry, RouteOverride
from app.schemas.settings import LLMSettingItem, LLMSettingsRead


async def load_into_registry(db: AsyncSession, registry: LLMRegistry) -> None:
    for row in (await db.execute(select(LLMSetting))).scalars():
        registry.set_override(
            row.scope, row.scope_id, row.task, RouteOverride(row.provider, row.model, row.params_json)
        )


async def read(db: AsyncSession, registry: LLMRegistry) -> LLMSettingsRead:
    rows = (await db.execute(select(LLMSetting).order_by(LLMSetting.id))).scalars()
    return LLMSettingsRead(
        available_providers=registry.available,
        default_provider=registry.settings.llm_default_provider,
        fallback_order=registry.settings.llm_fallback_order,
        env_routing=registry.settings.llm_task_routing,
        overrides=[
            LLMSettingItem(
                scope=r.scope,
                scope_id=r.scope_id,
                task=r.task,
                provider=r.provider,
                model=r.model,
                params=r.params_json,
            )  # fmt: skip
            for r in rows
        ],
    )


async def replace(db: AsyncSession, registry: LLMRegistry, items: list[LLMSettingItem]) -> LLMSettingsRead:
    for it in items:
        if it.task == "embedding" and it.provider == "claude":
            raise AppError("Claude는 임베딩을 지원하지 않습니다.", code="LLM_EMBEDDING_UNSUPPORTED")
        if it.task == "embedding" and it.scope == "space":
            raise AppError("임베딩 제공자는 전역으로만 설정할 수 있습니다.", code="LLM_EMBEDDING_GLOBAL_ONLY")
    old = list((await db.execute(select(LLMSetting))).scalars())
    for r in old:
        registry.set_override(r.scope, r.scope_id, r.task, None)
    await db.execute(delete(LLMSetting))
    for it in items:
        scope_id = 0 if it.scope == "global" else it.scope_id
        db.add(LLMSetting(scope=it.scope, scope_id=scope_id, task=it.task, provider=it.provider, model=it.model,
                          params_json=it.params))  # fmt: skip
        registry.set_override(it.scope, scope_id, it.task, RouteOverride(it.provider, it.model, it.params))
    await db.commit()
    return await read(db, registry)
