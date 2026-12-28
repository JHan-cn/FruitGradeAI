"""统计分析接口：总览、日趋势、等级/品种/操作员/规则分布（支持时间区间与交叉筛选）。

筛选口径说明：
- 任务级条件（时间区间、操作员）作用于 DetectionTask；
- 结果级条件（品种、等级、规则版本）作用于 DetectionResult；
- 人工复核后取“复核值优先”（reviewed_* 非空则用之），作为所有统计/导出的有效口径。
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import (
    DetectionResult,
    DetectionTask,
    FruitGradeRule,
    FruitInfo,
    ImageRecord,
    ModelInferenceLog,
    User,
)
from backend.security import require_permission
from shared.schemas import ok

router = APIRouter(prefix="/statistics", tags=["统计分析"])

# 人工复核后的“有效”取值（复核优先）
EFFECTIVE_GRADE = func.coalesce(DetectionResult.reviewed_grade, DetectionResult.grade)
EFFECTIVE_FRUIT_NAME = func.coalesce(DetectionResult.reviewed_fruit_name, DetectionResult.fruit_name)
EFFECTIVE_FRUIT_CODE = func.coalesce(DetectionResult.reviewed_fruit_code, DetectionResult.fruit_code)


def build_scope_conditions(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
    user_id: int | None = None,
    fruit_id: int | None = None,
    fruit_name: str | None = None,
    grade: str | None = None,
    rule_version: str | None = None,
) -> tuple[list, list, datetime | None, datetime | None]:
    """构建任务级/结果级筛选条件，供统计与导出复用。

    返回 (任务级条件列表, 结果级条件列表, 起始时间, 结束时间)。
    """
    cond_t: list = []
    cond_r: list = []
    start_dt = end_dt = None
    if start_date:
        start_dt = datetime.combine(start_date, time.min).replace(tzinfo=timezone.utc)
        cond_t.append(DetectionTask.created_at >= start_dt)
    if end_date:
        end_dt = datetime.combine(end_date, time.max).replace(tzinfo=timezone.utc)
        cond_t.append(DetectionTask.created_at <= end_dt)
    if user_id:
        cond_t.append(DetectionTask.user_id == user_id)
    if fruit_id:
        code = db.scalar(select(FruitInfo.fruit_code).where(FruitInfo.id == fruit_id))
        if code:
            cond_r.append(EFFECTIVE_FRUIT_CODE == code)
    elif fruit_name:
        cond_r.append(EFFECTIVE_FRUIT_NAME == fruit_name)
    if grade:
        cond_r.append(EFFECTIVE_GRADE == grade)
    if rule_version:
        cond_r.append(
            DetectionResult.rule_id.in_(
                select(FruitGradeRule.id).where(FruitGradeRule.version == rule_version)
            )
        )
    return cond_t, cond_r, start_dt, end_dt


def _results_query(cond_t: list, cond_r: list):
    """结果级基础查询：detection_result JOIN detection_task。"""
    return (
        select(DetectionResult)
        .join(DetectionTask, DetectionResult.task_id == DetectionTask.id)
        .where(*cond_t, *cond_r)
    )


@router.get("/overview", summary="总览统计")
def overview(
    days: int = Query(7, ge=1, le=90),
    start_date: date | None = Query(None, description="开始日期"),
    end_date: date | None = Query(None, description="结束日期"),
    fruit_id: int | None = Query(None, description="品种ID"),
    fruit_name: str | None = Query(None, description="品种名称（与 fruit_id 二选一）"),
    grade: str | None = Query(None, description="等级（复核值优先）"),
    user_id: int | None = Query(None, description="操作员ID"),
    rule_version: str | None = Query(None, description="规则版本"),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("statistics:view", "dashboard:view")),
):
    cond_t, cond_r, _, _ = build_scope_conditions(
        db, start_date, end_date, user_id, fruit_id, fruit_name, grade, rule_version
    )
    res_q = _results_query(cond_t, cond_r)

    total_tasks = db.scalar(select(func.count()).select_from(DetectionTask).where(*cond_t)) or 0
    success_tasks = (
        db.scalar(
            select(func.count())
            .select_from(DetectionTask)
            .where(*cond_t, DetectionTask.status == "SUCCESS")
        )
        or 0
    )
    failed_tasks = (
        db.scalar(
            select(func.count())
            .select_from(DetectionTask)
            .where(*cond_t, DetectionTask.status == "FAILED")
        )
        or 0
    )
    skipped_tasks = (
        db.scalar(
            select(func.count())
            .select_from(DetectionTask)
            .where(*cond_t, DetectionTask.status == "SKIPPED")
        )
        or 0
    )

    # 任务级统计（total_images 按任务关联图片计数；带结果条件时限定“有匹配结果的图片”）
    image_total = (
        db.scalar(
            select(func.count())
            .select_from(ImageRecord)
            .join(DetectionTask, DetectionTask.image_id == ImageRecord.id)
            .where(*cond_t)
        )
        or 0
    )
    if cond_r and total_tasks:
        exists_sub = select(DetectionResult.id).where(
            DetectionResult.task_id == DetectionTask.id, *cond_r
        )
        matched_tasks = db.scalar(
            select(func.count())
            .select_from(DetectionTask)
            .where(*cond_t, exists_sub.exists())
        ) or 0
        total_images = db.scalar(
            select(func.count())
            .select_from(ImageRecord)
            .join(DetectionTask, DetectionTask.image_id == ImageRecord.id)
            .where(*cond_t, exists_sub.exists())
        ) or 0
    else:
        matched_tasks = total_tasks
        total_images = image_total

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    today_tasks = (
        db.scalar(
            select(func.count())
            .select_from(DetectionTask)
            .where(*cond_t, DetectionTask.created_at >= today_start)
        )
        or 0
    )

    avg_score = db.scalar(select(func.avg(DetectionResult.score)).select_from(res_q.subquery())) or 0.0
    avg_cost = (
        db.scalar(
            select(func.avg(ModelInferenceLog.cost_ms))
            .join(DetectionTask, ModelInferenceLog.task_id == DetectionTask.id)
            .where(*cond_t)
        )
        or 0.0
    )

    grade_rows = db.execute(
        select(EFFECTIVE_GRADE, func.count())
        .join(DetectionTask, DetectionResult.task_id == DetectionTask.id)
        .where(*cond_t, *cond_r)
        .group_by(EFFECTIVE_GRADE)
    ).all()
    fruit_rows = db.execute(
        select(EFFECTIVE_FRUIT_NAME, func.count())
        .join(DetectionTask, DetectionResult.task_id == DetectionTask.id)
        .where(*cond_t, *cond_r, EFFECTIVE_FRUIT_NAME.is_not(None))
        .group_by(EFFECTIVE_FRUIT_NAME)
    ).all()

    # 近 N 天趋势（date() 在 PostgreSQL / SQLite 均可用）
    since = (datetime.now(timezone.utc) - timedelta(days=days - 1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    day_col = func.date(DetectionTask.created_at)
    trend_stmt = (
        select(day_col, func.count())
        .select_from(DetectionTask)
        .where(*cond_t, DetectionTask.created_at >= since)
    )
    if cond_r:
        exists_sub = select(DetectionResult.id).where(
            DetectionResult.task_id == DetectionTask.id, *cond_r
        )
        trend_stmt = trend_stmt.where(exists_sub.exists())
    trend_rows = db.execute(trend_stmt.group_by(day_col).order_by(day_col)).all()
    trend_map = {str(day): int(count) for day, count in trend_rows}
    daily_trend = [
        {
            "date": (since + timedelta(days=offset)).strftime("%Y-%m-%d"),
            "count": int(trend_map.get(str((since + timedelta(days=offset)).date()), 0)),
        }
        for offset in range(days)
    ]

    # 人工复核统计
    reviewed_total = db.scalar(
        select(func.count()).select_from(res_q.subquery()).where(DetectionResult.id.is_not(None))
    ) or 0
    reviewed_rows = db.execute(
        select(
            DetectionResult.id,
            DetectionResult.grade,
            DetectionResult.reviewed_grade,
            DetectionResult.fruit_code,
            DetectionResult.reviewed_fruit_code,
            DetectionResult.fruit_name,
            DetectionResult.reviewed_fruit_name,
        )
        .join(DetectionTask, DetectionResult.task_id == DetectionTask.id)
        .where(*cond_t, *cond_r, DetectionResult.reviewed_at.is_not(None))
    ).all()
    reviewed_count = len(reviewed_rows)
    corrected_count = sum(
        1
        for _id, grade_v, review_grade, fcode, review_code, fname, review_name in reviewed_rows
        if (review_grade is not None and review_grade != (grade_v or ""))
        or (review_code is not None and review_code != (fcode or ""))
        or (review_name is not None and review_name != (fname or ""))
    )

    return ok(
        {
            "total_images": total_images,
            "total_tasks": matched_tasks,
            "success_tasks": success_tasks,
            "failed_tasks": failed_tasks,
            "skipped_tasks": skipped_tasks,
            "today_tasks": today_tasks,
            "avg_score": round(float(avg_score), 2),
            "avg_cost_ms": round(float(avg_cost), 2),
            "grade_distribution": {str(k or "未分级"): int(v) for k, v in grade_rows},
            "fruit_distribution": {str(k or "未知"): int(v) for k, v in fruit_rows},
            "daily_trend": daily_trend,
            "result_total": reviewed_total,
            "reviewed_count": reviewed_count,
            "corrected_count": corrected_count,
            "correction_rate": (
                round(corrected_count / reviewed_count * 100, 2) if reviewed_count else 0.0
            ),
        }
    )


@router.get("/daily", summary="日检测量趋势")
def daily(
    days: int = Query(14, ge=1, le=90),
    start_date: date | None = Query(None, description="开始日期"),
    end_date: date | None = Query(None, description="结束日期"),
    user_id: int | None = Query(None, description="操作员ID"),
    fruit_id: int | None = Query(None),
    fruit_name: str | None = Query(None),
    grade: str | None = Query(None),
    rule_version: str | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("statistics:view", "dashboard:view")),
):
    cond_t, cond_r, _, _ = build_scope_conditions(
        db, start_date, end_date, user_id, fruit_id, fruit_name, grade, rule_version
    )
    since = (datetime.now(timezone.utc) - timedelta(days=days - 1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    day_col = func.date(DetectionTask.created_at)
    stmt = (
        select(day_col, func.count())
        .select_from(DetectionTask)
        .where(*cond_t, DetectionTask.created_at >= since)
    )
    if cond_r:
        exists_sub = select(DetectionResult.id).where(
            DetectionResult.task_id == DetectionTask.id, *cond_r
        )
        stmt = stmt.where(exists_sub.exists())
    rows = db.execute(stmt.group_by(day_col).order_by(day_col)).all()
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


def _grade_window(
    start_date: date | None, end_date: date | None
) -> tuple[date, date, int, date, date]:
    """计算本期/上期窗口：默认最近 7 天，上期与本期等长。"""
    today = date.today()
    if start_date and end_date:
        start, end = start_date, end_date
        if start > end:
            start, end = end, start
        length = (end - start).days + 1
    else:
        end = today
        start = today - timedelta(days=6)
        length = 7
    prev_start = start - timedelta(days=length)
    prev_end = start - timedelta(days=1)
    return start, end, length, prev_start, prev_end


@router.get("/grades", summary="等级分布（含上期环比）")
def grades(
    start_date: date | None = Query(None, description="本期开始日期"),
    end_date: date | None = Query(None, description="本期结束日期"),
    fruit_id: int | None = Query(None),
    fruit_name: str | None = Query(None),
    user_id: int | None = Query(None),
    rule_version: str | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("statistics:view", "dashboard:view")),
):
    start, end, _, prev_start, prev_end = _grade_window(start_date, end_date)

    def _rows(s: date, e: date) -> list[tuple[str | None, int]]:
        cond_t = [DetectionTask.created_at >= datetime.combine(s, time.min).replace(tzinfo=timezone.utc)]
        if e is not None:
            cond_t.append(DetectionTask.created_at <= datetime.combine(e, time.max).replace(tzinfo=timezone.utc))
        if user_id:
            cond_t.append(DetectionTask.user_id == user_id)
        cond_r = []
        if fruit_id:
            code = db.scalar(select(FruitInfo.fruit_code).where(FruitInfo.id == fruit_id))
            if code:
                cond_r.append(EFFECTIVE_FRUIT_CODE == code)
        elif fruit_name:
            cond_r.append(EFFECTIVE_FRUIT_NAME == fruit_name)
        if rule_version:
            cond_r.append(
                DetectionResult.rule_id.in_(
                    select(FruitGradeRule.id).where(FruitGradeRule.version == rule_version)
                )
            )
        rows = db.execute(
            select(EFFECTIVE_GRADE, func.count())
            .join(DetectionTask, DetectionResult.task_id == DetectionTask.id)
            .where(*cond_t, *cond_r)
            .group_by(EFFECTIVE_GRADE)
        ).all()
        return [(str(k or "未分级"), int(v)) for k, v in rows]

    cur = _rows(start, end)
    prev = _rows(prev_start, prev_end)
    prev_map = dict(prev)
    cur_map = dict(cur)
    total_cur = sum(cur_map.values()) or 1
    order = ["特级", "一级", "二级", "三级", "未分级"]
    items: list[dict] = []
    for grade_name in order:
        if grade_name not in cur_map and grade_name not in prev_map:
            continue
        count = cur_map.get(grade_name, 0)
        prev_count = prev_map.get(grade_name, 0)
        if prev_count:
            change = round((count - prev_count) / prev_count * 100, 2)
        else:
            change = None  # 上期为 0：本期若>0 视为“新增”
        items.append(
            {
                "grade": grade_name,
                "count": count,
                "ratio": round(count / total_cur * 100, 2),
                "prev_count": prev_count,
                "change": change,
            }
        )
    return ok(items)


@router.get("/fruits", summary="品种分布")
def fruits(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    user_id: int | None = Query(None),
    grade: str | None = Query(None),
    rule_version: str | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("statistics:view", "dashboard:view")),
):
    cond_t, cond_r, _, _ = build_scope_conditions(
        db, start_date, end_date, user_id, None, None, grade, rule_version
    )
    rows = db.execute(
        select(EFFECTIVE_FRUIT_CODE, EFFECTIVE_FRUIT_NAME, func.count())
        .join(DetectionTask, DetectionResult.task_id == DetectionTask.id)
        .where(*cond_t, *cond_r)
        .group_by(EFFECTIVE_FRUIT_CODE, EFFECTIVE_FRUIT_NAME)
        .order_by(func.count().desc())
    ).all()
    total = sum(int(c) for _, _, c in rows) or 1
    return ok(
        [
            {
                "fruit_code": code,
                "fruit_name": name or "未知",
                "count": int(count),
                "ratio": round(int(count) / total * 100, 2),
            }
            for code, name, count in rows
        ]
    )


@router.get("/operators", summary="操作员分布")
def operators(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    fruit_id: int | None = Query(None),
    fruit_name: str | None = Query(None),
    grade: str | None = Query(None),
    rule_version: str | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("statistics:view", "dashboard:view")),
):
    cond_t, cond_r, _, _ = build_scope_conditions(
        db, start_date, end_date, None, fruit_id, fruit_name, grade, rule_version
    )
    rows = db.execute(
        select(DetectionTask.user_id, User.username, User.real_name, func.count())
        .select_from(DetectionResult)
        .join(DetectionTask, DetectionResult.task_id == DetectionTask.id)
        .join(User, User.id == DetectionTask.user_id, isouter=True)
        .where(*cond_t, *cond_r)
        .group_by(DetectionTask.user_id, User.username, User.real_name)
        .order_by(func.count().desc())
    ).all()
    total = sum(int(c) for _, _, _, c in rows) or 1
    return ok(
        [
            {
                "user_id": uid,
                "username": username or "-",
                "real_name": real_name,
                "count": int(count),
                "ratio": round(int(count) / total * 100, 2),
            }
            for uid, username, real_name, count in rows
        ]
    )


@router.get("/rules", summary="规则版本分布")
def rules(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    user_id: int | None = Query(None),
    fruit_id: int | None = Query(None),
    fruit_name: str | None = Query(None),
    grade: str | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("statistics:view", "dashboard:view")),
):
    cond_t, cond_r, _, _ = build_scope_conditions(
        db, start_date, end_date, user_id, fruit_id, fruit_name, grade, None
    )
    rows = db.execute(
        select(FruitGradeRule.id, FruitGradeRule.rule_name, FruitGradeRule.version, func.count())
        .select_from(DetectionResult)
        .join(FruitGradeRule, DetectionResult.rule_id == FruitGradeRule.id, isouter=True)
        .join(DetectionTask, DetectionResult.task_id == DetectionTask.id)
        .where(*cond_t, *cond_r)
        .group_by(FruitGradeRule.id, FruitGradeRule.rule_name, FruitGradeRule.version)
        .order_by(func.count().desc())
    ).all()
    total = sum(int(c) for _, _, _, c in rows) or 1
    return ok(
        [
            {
                "rule_id": rid,
                "rule_name": rname or "未使用规则",
                "version": version or "-",
                "count": int(count),
                "ratio": round(int(count) / total * 100, 2),
            }
            for rid, rname, version, count in rows
        ]
    )