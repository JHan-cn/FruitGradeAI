"""日志查询：操作日志、模型推理日志、检测结果置信度明细。"""

from __future__ import annotations

from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.api.statistics import build_scope_conditions
from backend.db import get_db
from backend.models import (
    AiModel,
    DetectionResult,
    DetectionTask,
    ModelInferenceLog,
    OperationLog,
    User,
)
from backend.security import require_permission
from shared.schemas import ok, page

router = APIRouter(prefix="/logs", tags=["日志查询"])


def _dt_range(start_date: date | None, end_date: date | None) -> tuple[datetime | None, datetime | None]:
    start_dt = None
    end_dt = None
    if start_date:
        start_dt = datetime.combine(start_date, time.min).replace(tzinfo=timezone.utc)
    if end_date:
        end_dt = datetime.combine(end_date, time.max).replace(tzinfo=timezone.utc)
    return start_dt, end_dt


@router.get("/operations", summary="操作日志查询")
def operation_logs(
    page_no: int = Query(1, alias="page", ge=1),
    page_size: int = Query(20, ge=1, le=200),
    module: str | None = Query(None, description="模块"),
    action: str | None = Query(None, description="动作"),
    user_id: int | None = Query(None, description="操作人ID"),
    keyword: str | None = Query(None, description="关键词（匹配路径或请求体）"),
    status_code: int | None = Query(None, description="HTTP 状态码"),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("detection:view", "statistics:view")),
):
    start_dt, end_dt = _dt_range(start_date, end_date)
    stmt = select(OperationLog)
    conditions: list = []
    if module:
        conditions.append(OperationLog.module == module)
    if action:
        conditions.append(OperationLog.action == action)
    if user_id:
        conditions.append(OperationLog.user_id == user_id)
    if status_code is not None:
        conditions.append(OperationLog.status_code == status_code)
    if keyword:
        conditions.append(
            or_(
                OperationLog.path.like(f"%{keyword}%"),
                OperationLog.module.like(f"%{keyword}%"),
                OperationLog.action.like(f"%{keyword}%"),
            )
        )
    if start_dt:
        conditions.append(OperationLog.created_at >= start_dt)
    if end_dt:
        conditions.append(OperationLog.created_at <= end_dt)
    if conditions:
        stmt = stmt.where(*conditions)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(OperationLog.id.desc()).offset((page_no - 1) * page_size).limit(page_size)
    ).all()
    users = {u.id: u for u in db.scalars(select(User))}
    items: list[dict] = []
    for log in rows:
        u = users.get(log.user_id)
        items.append(
            {
                "id": log.id,
                "module": log.module,
                "action": log.action,
                "path": log.path,
                "method": log.method,
                "user_id": log.user_id,
                "username": u.username if u else None,
                "real_name": u.real_name if u else None,
                "status_code": log.status_code,
                "cost_ms": log.cost_ms,
                "ip": log.ip,
                "params": log.params,
                "created_at": log.created_at,
            }
        )
    return ok(page(items, total, page_no, page_size))


@router.get("/inference", summary="模型推理日志查询")
def inference_logs(
    page_no: int = Query(1, alias="page", ge=1),
    page_size: int = Query(20, ge=1, le=200),
    model_id: int | None = Query(None),
    success: int | None = Query(None, ge=0, le=1, description="1=成功 0=失败"),
    min_cost_ms: int | None = Query(None, ge=0),
    max_cost_ms: int | None = Query(None, ge=0),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("detection:view", "statistics:view")),
):
    start_dt, end_dt = _dt_range(start_date, end_date)
    stmt = select(ModelInferenceLog)
    conditions: list = []
    if model_id:
        conditions.append(ModelInferenceLog.model_id == model_id)
    if success is not None:
        conditions.append(ModelInferenceLog.success == success)
    if min_cost_ms is not None:
        conditions.append(ModelInferenceLog.cost_ms >= min_cost_ms)
    if max_cost_ms is not None:
        conditions.append(ModelInferenceLog.cost_ms <= max_cost_ms)
    if start_dt:
        conditions.append(ModelInferenceLog.created_at >= start_dt)
    if end_dt:
        conditions.append(ModelInferenceLog.created_at <= end_dt)
    if conditions:
        stmt = stmt.where(*conditions)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(ModelInferenceLog.id.desc()).offset((page_no - 1) * page_size).limit(page_size)
    ).all()
    models = {m.id: m for m in db.scalars(select(AiModel))}
    tasks = {t.id: t for t in db.scalars(select(DetectionTask))}
    items: list[dict] = []
    for log in rows:
        m = models.get(log.model_id)
        t = tasks.get(log.task_id)
        items.append(
            {
                "id": log.id,
                "model_id": log.model_id,
                "model_name": m.model_name if m else None,
                "model_type": m.model_type if m else None,
                "task_id": log.task_id,
                "task_no": t.task_no if t else None,
                "input_ref": log.input_ref,
                "output_summary": log.output_summary,
                "cost_ms": log.cost_ms,
                "success": log.success,
                "error_message": log.error_message,
                "created_at": log.created_at,
            }
        )
    return ok(page(items, total, page_no, page_size))


@router.get("/results", summary="检测结果明细（按置信度/等级/品种筛选）")
def result_logs(
    page_no: int = Query(1, alias="page", ge=1),
    page_size: int = Query(20, ge=1, le=200),
    min_confidence: float | None = Query(None, ge=0, le=1, description="最低置信度"),
    max_confidence: float | None = Query(None, ge=0, le=1, description="最高置信度"),
    grade: str | None = Query(None, description="等级（复核值优先）"),
    fruit_id: int | None = Query(None),
    fruit_name: str | None = Query(None),
    backend: str | None = Query(None, description="推理后端，如 yolo/opencv/vlm"),
    reviewed: int | None = Query(None, ge=0, le=1, description="0=未复核 1=已复核"),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("detection:view", "statistics:view")),
):
    cond_t, cond_r, _, _ = build_scope_conditions(
        db, start_date, end_date, None, fruit_id, fruit_name, grade, None
    )
    cond_r2 = list(cond_r)
    if min_confidence is not None:
        cond_r2.append(DetectionResult.confidence >= min_confidence)
    if max_confidence is not None:
        cond_r2.append(DetectionResult.confidence <= max_confidence)
    if backend:
        cond_r2.append(DetectionTask.detector == backend)
    if reviewed == 1:
        cond_r2.append(DetectionResult.reviewed_at.is_not(None))
    elif reviewed == 0:
        cond_r2.append(DetectionResult.reviewed_at.is_(None))
    total = db.scalar(
        select(func.count())
        .select_from(DetectionResult)
        .join(DetectionTask, DetectionResult.task_id == DetectionTask.id)
        .where(*cond_t, *cond_r2)
    ) or 0
    rows = db.execute(
        select(
            DetectionTask.task_no,
            DetectionResult.id,
            DetectionResult.fruit_index,
            DetectionTask.detector,
            DetectionResult.fruit_code,
            DetectionResult.fruit_name,
            DetectionResult.reviewed_fruit_code,
            DetectionResult.reviewed_fruit_name,
            DetectionResult.grade,
            DetectionResult.reviewed_grade,
            DetectionResult.confidence,
            DetectionResult.score,
            DetectionResult.bbox,
            DetectionResult.reviewed_at,
            DetectionResult.created_at,
        )
        .join(DetectionTask, DetectionResult.task_id == DetectionTask.id)
        .where(*cond_t, *cond_r2)
        .order_by(DetectionResult.confidence.desc(), DetectionResult.id.desc())
        .offset((page_no - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        {
            "task_no": r[0],
            "result_id": r[1],
            "fruit_index": r[2],
            "backend": r[3],
            "fruit_code": r[4],
            "fruit_name": r[5],
            "reviewed_fruit_code": r[6],
            "reviewed_fruit_name": r[7],
            "grade": r[8],
            "reviewed_grade": r[9],
            "confidence": float(r[10]) if r[10] is not None else None,
            "score": float(r[11]) if r[11] is not None else None,
            "bbox": r[12],
            "reviewed_at": r[13],
            "created_at": r[14],
        }
        for r in rows
    ]
    return ok(page(items, total, page_no, page_size))