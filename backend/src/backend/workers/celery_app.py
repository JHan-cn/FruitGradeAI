"""Celery 应用（可选）：CELERY_ENABLED=true 时启用 Redis 队列。"""

from __future__ import annotations

from celery import Celery

from backend.config import settings

celery_app = Celery(
    "fruitgrade",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["backend.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Shanghai",
    enable_utc=False,
    task_track_started=True,
    task_time_limit=300,
    worker_max_tasks_per_child=200,
)