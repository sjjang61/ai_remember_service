from __future__ import annotations

import os
import warnings

from celery import Celery
from celery.exceptions import SecurityWarning

from app.core.config import get_settings
from app.core.logging import configure_logging

configure_logging()

# 회사 디렉터리 계정처럼 그룹 정보가 로컬에 없으면 Celery 는 root 로 가정해 경고한다.
# 실제 root 가 아닐 때만 이 오탐 경고를 숨긴다 (root 로 실행하면 경고는 그대로 보인다).
if hasattr(os, "geteuid") and os.geteuid() != 0:
    warnings.filterwarnings("ignore", category=SecurityWarning)
_s = get_settings()

celery_app = Celery("dasi_uri", broker=_s.redis_url, backend=_s.redis_url, include=["app.workers.tasks"])
celery_app.conf.update(
    # 공용 Redis 를 여러 프로젝트가 함께 쓰므로 기본 큐("celery") 대신 전용 큐를 쓴다
    task_default_queue="dasi_uri",
    # 결과 키도 다른 프로젝트와 섞이지 않도록 접두사를 둔다
    result_backend_transport_options={"global_keyprefix": "dasi_uri:"},
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_always_eager=_s.celery_task_always_eager,
    task_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    beat_schedule={
        "purge-deletion-requests": {
            "task": "app.workers.tasks.process_deletion_requests",
            "schedule": 3600.0,
        },
    },
)
