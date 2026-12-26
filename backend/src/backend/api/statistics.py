"""统计分析接口：总览、日趋势、等级/品种分布。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import DetectionResult, DetectionTask, ImageRecord, ModelInferenceLog, User
from backend.security import require_permission
from shared.schemas import ok

router = APIRouter(prefix="/statistics", tags=["统计分析"])


@router.get("/overview", summary="总览统计")
def overview(
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("statistics:view", "dashboard:view")),
):
    total_images = db.scalar(select(func.count()).select_from(ImageRecord)) or 0
    total_tasks = db.scalar(select(func.count()).select_from(DetectionTask)) or 0
    success_tasks = db.scalar(
        select(func.count()).select_from(DetectionTask).where(DetectionTask.status == "SUCCESS")
    ) or 0
    failed_tasks = db.scalar(
        select(func.count()).select_from(DetectionTask).where(DetectionTask.status == "FAILED")
    ) or 0
    skipped_tasks = db.scalar(
        select(func.count()).select_from(DetectionTask).where(DetectionTask.status == "SKIPPED")
    ) or 0

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    today_tasks = db.scalar(
        select(func.count()).select_from(DetectionTask).where(DetectionTask.created_at >= today_start)
    ) or 0

    avg_score = db.scalar(select(func.avg(DetectionResult.score))) or 0.0
    avg_cost = db.scalar(select(func.avg(ModelInferenceLog.cost_ms))) or 0.0

    grade_rows = db.execute(
        select(DetectionResult.grade, func.count()).group_by(DetectionResult.grade)
    ).all()
    fruit_rows = db.execute(
        select(DetectionResult.fruit_name, func.count())
        .where(DetectionResult.fruit_name.is_not(None))
        .group_by(DetectionResult.fruit_name)
    ).all()

    # 近 N 天趋势（date() 在 PostgreSQL / SQLite 均可用）
    since = (datetime.now(timezone.utc) - timedelta(days=days - 1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    day_col = func.date(DetectionTask.created_at)
    trend_rows = db.execute(
        select(day_col, func.count())
        .where(DetectionTask.created_at >= since)
        .group_by(day_col)
        .order_by(day_col)
    ).all()
    trend_map = {str(day): count for day, count in trend_rows}
    daily_trend = [
        {
            "date": (since + timedelta(days=offset)).strftime("%Y-%m-%d"),
            "count": int(trend_map.get(str((since + timedelta(days=offset)).date()), 0)),
        }
        for offset in range(days)
    ]

    return ok(
        {
            "total_images": total_images,
            "total_tasks": total_tasks,
            "success_tasks": success_tasks,
            "failed_tasks": failed_tasks,
            "skipped_tasks": skipped_tasks,
            "today_tasks": today_tasks,
            "avg_score": round(float(avg_score), 2),
            "avg_cost_ms": round(float(avg_cost), 2),
            "grade_distribution": {str(k or "未分级"): int(v) for k, v in grade_rows},
            "fruit_distribution": {str(k or "未知"): int(v) for k, v in fruit_rows},
            "daily_trend": daily_trend,
        }
    )


@router.get("/daily", summary="日检测量趋势")
def daily(
    days: int = Query(14, ge=1, le=90),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("statistics:view", "dashboard:view")),
):
    since = (datetime.now(timezone.utc) - timedelta(days=days - 1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    day_col = func.date(DetectionTask.created_at)
    rows = db.execute(
        select(day_col, func.count()).where(DetectionTask.created_at >= since).group_by(day_col).order_by(day_col)
    ).all()
    data = {str(day): int(count) for day, count in rows}
    return ok(
        [
            {
                "date": (since + timedelta(days=offset)).strftime("%Y-%m-%d"),
                "count": data.get(str((since + timedelta(days=offset)).date()), 0),
            }
            for offset in range(days)
        ]
    )


@router.get("/grades", summary="等级分布")
def grades(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("statistics:view", "dashboard:view")),
):
    rows = db.execute(select(DetectionResult.grade, func.count()).group_by(DetectionResult.grade)).all()
    total = sum(int(c) for _, c in rows) or 1
    return ok(
        [
            {
                "grade": grade or "未分级",
                "count": int(count),
                "ratio": round(int(count) / total * 100, 2),
            }
            for grade, count in rows
        ]
    )