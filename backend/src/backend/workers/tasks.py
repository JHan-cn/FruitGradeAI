"""Celery 任务定义。"""

from __future__ import annotations

from backend.workers.celery_app import celery_app


@celery_app.task(name="detection.execute", bind=True, max_retries=1)
def execute_detection_task(self, task_id: int) -> int:
    from backend.services.task_runner import run_task

    run_task(task_id)
    return task_id