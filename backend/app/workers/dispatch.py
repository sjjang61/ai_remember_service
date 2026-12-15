"""태스크 enqueue 추상화. API 코드는 Celery를 직접 import 하지 않는다 (테스트에서 교체 가능)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

Dispatcher = Callable[[str, dict[str, Any]], None]


def _celery_dispatch(name: str, kwargs: dict[str, Any]) -> None:
    from app.workers.celery_app import celery_app

    celery_app.send_task(f"app.workers.tasks.{name}", kwargs=kwargs)


_dispatcher: Dispatcher = _celery_dispatch


def set_dispatcher(fn: Dispatcher) -> None:
    global _dispatcher
    _dispatcher = fn


def reset_dispatcher() -> None:
    global _dispatcher
    _dispatcher = _celery_dispatch


def enqueue(name: str, **kwargs: Any) -> None:
    _dispatcher(name, kwargs)
