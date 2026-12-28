"""检测任务接口：创建、查询、详情、重试、取消、一键检测（拍照即测）、人工复核。"""

from __future__ import annotations

import asyncio
import re
import uuid
from datetime import date, datetime, time, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.api.images import read_upload_limited, save_upload
from backend.config import settings
from backend.db import get_db
from backend.models import (
    DetectionResult,
    DetectionTask,
    FruitCategory,
    FruitGradeRule,
    FruitInfo,
    ImageRecord,
    User,
)
from backend.schemas import DetectionCreateRequest, ResultOut, ResultReviewRequest, TaskOut
from backend.security import ensure_owner_or_admin, require_permission, require_roles
from backend.services.storage_cleanup import delete_files_by_urls
from backend.services.task_runner import dispatch_task, run_task
from shared.constants import DEFAULT_GRADE_THRESHOLDS, DEFAULT_GRADING_WEIGHTS
from shared.exceptions import BizError, NotFoundError
from shared.schemas import ok, page

router = APIRouter(prefix="/detection", tags=["检测任务"])


def _gen_task_no(db: Session) -> str:
    """按当日最大流水号 +1 生成任务号（比 count 更稳，删过任务后也不会撞号）。"""
    today = datetime.now().strftime("%Y%m%d")
    prefix = f"DET{today}"
    last = db.scalar(
        select(func.max(DetectionTask.task_no)).where(DetectionTask.task_no.like(f"{prefix}%"))
    )
    seq = 1
    if last and last.startswith(prefix) and last[len(prefix):].isdigit():
        seq = int(last[len(prefix):]) + 1
    for _ in range(200):
        candidate = f"{prefix}{seq:04d}"
        if not db.scalar(select(DetectionTask.id).where(DetectionTask.task_no == candidate)):
            return candidate
        seq += 1
    return f"{prefix}{uuid.uuid4().hex[:4].upper()}"


def _insert_task(db: Session, fields: dict) -> DetectionTask:
    """插入新任务；并发下撞上 task_no 唯一约束时撤销并换号重试，而不是直接报 500。"""
    last_error: Exception | None = None
    for _ in range(5):
        task = DetectionTask(task_no=_gen_task_no(db), **fields)
        db.add(task)
        try:
            db.commit()
            return task
        except IntegrityError as exc:
            db.rollback()
            if "task_no" not in str(exc):
                raise
            last_error = exc
    raise BizError("任务编号生成冲突，请稍后重试") from last_error


def _task_to_dict(db: Session, task: DetectionTask) -> dict:
    item = TaskOut.model_validate(task).model_dump()
    image = db.get(ImageRecord, task.image_id)
    item["image_url"] = image.url if image else None
    results = db.scalars(
        select(DetectionResult).where(DetectionResult.task_id == task.id).order_by(DetectionResult.fruit_index)
    ).all()
    item["result_count"] = len(results)
    # 品种名去重保序：单品种显示「西瓜」，多品种显示「西瓜 / 草莓」
    # 取人工复核后的有效品种名（复核优先）
    item["fruit_names"] = list(
        dict.fromkeys([(r.reviewed_fruit_name or r.fruit_name) for r in results if r.reviewed_fruit_name or r.fruit_name])
    )
    first = results[0] if results else None
    item["top_grade"] = (first.reviewed_grade or first.grade) if first else None
    item["annotated_image_url"] = first.annotated_image_url if first else None
    item["reviewed_count"] = sum(1 for r in results if r.reviewed_at is not None)
    return item


def _results_of(db: Session, task_id: int) -> list[dict]:
    rows = db.scalars(
        select(DetectionResult).where(DetectionResult.task_id == task_id).order_by(DetectionResult.fruit_index)
    ).all()
    reviewer_ids = {r.reviewed_by for r in rows if r.reviewed_by is not None}
    reviewers: dict[int, str] = {}
    if reviewer_ids:
        reviewers = {
            u.id: (u.real_name or u.username or str(u.id))
            for u in db.scalars(select(User).where(User.id.in_(reviewer_ids)))
        }
    items: list[dict] = []
    for row in rows:
        item = ResultOut.model_validate(row).model_dump()
        item["reviewed_by_name"] = reviewers.get(row.reviewed_by) if row.reviewed_by is not None else None
        items.append(item)
    return items


@router.post("/tasks", summary="创建检测任务")
def create_task(
    payload: DetectionCreateRequest,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("detection:create")),
):
    image = db.get(ImageRecord, payload.image_id)
    if image is None:
        raise NotFoundError("图片不存在，请先上传")
    task = _insert_task(
        db,
        {
            "image_id": image.id,
            "fruit_id": payload.fruit_id,
            "rule_id": payload.rule_id,
            "detector": (payload.detector or "auto"),
            "user_id": current.id,
            "status": "PENDING",
            "progress": 0,
        },
    )

    if settings.celery_enabled:
        dispatch_task(task.id)
    else:
        background.add_task(run_task, task.id)
    return ok(_task_to_dict(db, task), "任务创建成功")


@router.get("/tasks", summary="检测任务列表")
def list_tasks(
    page_no: int = Query(1, alias="page", ge=1),
    page_size: int = Query(10, ge=1, le=100),
    status: str | None = None,
    keyword: str | None = None,
    task_type: str | None = None,
    start_date: date | None = Query(None, description="开始日期"),
    end_date: date | None = Query(None, description="结束日期"),
    user_id: int | None = Query(None, description="操作员ID"),
    fruit_id: int | None = Query(None, description="品种ID"),
    fruit_name: str | None = Query(None, description="品种名称"),
    grade: str | None = Query(None, description="等级（复核值优先）"),
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("detection:view")),
):
    stmt = select(DetectionTask)
    conditions: list = []
    if status:
        stmt = stmt.where(DetectionTask.status == status)
    if task_type:
        stmt = stmt.where(DetectionTask.task_type == task_type)
    if keyword:
        stmt = stmt.where(DetectionTask.task_no.like(f"%{keyword}%"))
    if start_date:
        conditions.append(DetectionTask.created_at >= datetime.combine(start_date, time.min).replace(tzinfo=timezone.utc))
    if end_date:
        conditions.append(DetectionTask.created_at <= datetime.combine(end_date, time.max).replace(tzinfo=timezone.utc))
    if user_id:
        conditions.append(DetectionTask.user_id == user_id)
    if conditions:
        stmt = stmt.where(*conditions)
    # 结果级筛选：需要 task 至少存在一条匹配的结果
    res_cond: list = []
    if fruit_id:
        fruit = db.get(FruitInfo, fruit_id)
        if fruit:
            res_cond.append(func.coalesce(DetectionResult.reviewed_fruit_code, DetectionResult.fruit_code) == fruit.fruit_code)
    elif fruit_name:
        res_cond.append(func.coalesce(DetectionResult.reviewed_fruit_name, DetectionResult.fruit_name) == fruit_name)
    if grade:
        res_cond.append(func.coalesce(DetectionResult.reviewed_grade, DetectionResult.grade) == grade)
    if res_cond:
        stmt = stmt.where(
            DetectionTask.id.in_(
                select(DetectionResult.task_id).where(and_(*res_cond))
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(DetectionTask.id.desc()).offset((page_no - 1) * page_size).limit(page_size)
    ).all()
    items = [_task_to_dict(db, row) for row in rows]
    return ok(page(items, total, page_no, page_size))


@router.get("/tasks/{task_id}", summary="任务详情与结果")
def get_task(task_id: int, db: Session = Depends(get_db), _: User = Depends(require_permission("detection:view"))):
    task = db.get(DetectionTask, task_id)
    if task is None:
        raise NotFoundError("任务不存在")
    item = _task_to_dict(db, task)
    item["results"] = _results_of(db, task.id)
    return ok(item)


@router.get("/tasks/{task_id}/results", summary="任务结果列表")
def get_results(task_id: int, db: Session = Depends(get_db), _: User = Depends(require_permission("detection:view"))):
    task = db.get(DetectionTask, task_id)
    if task is None:
        raise NotFoundError("任务不存在")
    return ok(_results_of(db, task_id))


@router.post("/tasks/{task_id}/retry", summary="重试任务")
def retry_task(
    task_id: int,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("detection:create")),
):
    task = db.get(DetectionTask, task_id)
    if task is None:
        raise NotFoundError("任务不存在")
    # 只能重试自己的任务；管理员可操作任意任务
    ensure_owner_or_admin(db, current, task.user_id, "检测任务")
    if task.status == "PROCESSING":
        raise BizError("任务正在执行中，请稍后再试")
    task.status = "PENDING"
    task.progress = 0
    task.error_message = None
    task.started_at = None
    task.finished_at = None
    db.commit()
    if settings.celery_enabled:
        dispatch_task(task.id)
    else:
        background.add_task(run_task, task.id)
    return ok(_task_to_dict(db, task), "已重新提交")


@router.post("/tasks/{task_id}/adopt", summary="把大模型推测的库外水果采纳为正式品种")
def adopt_unregistered(
    task_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    """把任务中「未入库」的品种写成正式品种，并自动生成一套默认分级规则（幂等）。"""
    task = db.get(DetectionTask, task_id)
    if task is None:
        raise NotFoundError("任务不存在")
    rows = db.scalars(
        select(DetectionResult).where(DetectionResult.task_id == task_id).order_by(DetectionResult.fruit_index)
    ).all()
    created: list[dict] = []
    skipped: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        name = (row.fruit_name or "").strip()
        if row.fruit_code or not name or name in ("未知水果", "未知") or name in seen:
            continue
        seen.add(name)
        if db.scalar(select(FruitInfo).where(FruitInfo.fruit_name == name)):
            skipped.append({"name": name, "reason": "品种已存在"})
            continue
        proposed = (row.grading_detail or {}).get("proposed") or {}
        en = str(proposed.get("en") or "").strip()
        code = re.sub(r"[^A-Z0-9_]", "", en.upper().replace(" ", "_").replace("-", "_"))[:24] if en else ""
        if not code:
            code = "AUTO_" + uuid.uuid4().hex[:6].upper()
        base, seq = code, 1
        while db.scalar(select(FruitInfo).where(FruitInfo.fruit_code == code)):
            seq += 1
            code = f"{base}_{seq}"
        category_name = str(proposed.get("category") or "").strip()
        category_id = None
        if category_name:
            category = db.scalar(select(FruitCategory).where(FruitCategory.category_name == category_name))
            category_id = category.id if category else None
        fruit = FruitInfo(
            fruit_code=code,
            fruit_name=name,
            category_id=category_id,
            aliases=[en] if en else [],
            description=f"由大模型在任务 {task.task_no} 中识别后采纳",
            status=1,
        )
        db.add(fruit)
        db.flush()
        db.add(
            FruitGradeRule(
                fruit_id=fruit.id,
                rule_name=f"{name}默认分级规则",
                version="v1",
                weights=DEFAULT_GRADING_WEIGHTS,
                thresholds=DEFAULT_GRADE_THRESHOLDS,
                size_range={"min": 65, "max": 95},
                is_default=1,
            )
        )
        created.append({"name": name, "code": code, "category": category_name or None})
    # 采纳后回填本任务结果里的品种编码：品种已在库里（含本次新建）的，编码一律补齐，
    # 避免结果页一直显示「未入库」、按品种统计时漏掉这些水果。
    code_by_name = {
        f.fruit_name: f.fruit_code for f in db.scalars(select(FruitInfo)).all() if f.fruit_name and f.fruit_code
    }
    filled = 0
    for row in rows:
        if row.fruit_code:
            continue
        code = code_by_name.get((row.fruit_name or "").strip())
        if code:
            row.fruit_code = code
            filled += 1
    db.commit()
    return ok(
        {"created": created, "skipped": skipped, "filled": filled},
        (
            f"已采纳 {len(created)} 个品种并生成默认规则"
            + (f"，回填 {filled} 条结果编码" if filled else "")
        )
        if created
        else (f"品种已在库，回填 {filled} 条结果编码" if filled else "没有可采纳的新品种"),
    )


@router.post("/tasks/{task_id}/cancel", summary="取消排队中/检测中的任务")
def cancel_running_task(
    task_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("detection:create")),
):
    """把排队中或检测中的任务标记为 CANCELLED，并保留任务记录。

    与 DELETE 的区别：DELETE 对未开始的任务是物理删除（用于「删除记录」），
    取消则留下痕迹，检测记录页可按「已取消」筛出。置为 CANCELLED 后 task_runner
    的最终状态写入带 WHERE status='PROCESSING'，本次结果不会落库、也不会把状态覆盖回去。
    """
    task = db.get(DetectionTask, task_id)
    if task is None:
        raise NotFoundError("任务不存在")
    ensure_owner_or_admin(db, current, task.user_id, "检测任务")
    if task.status == "CANCELLED":
        return ok(_task_to_dict(db, task), "任务已是已取消状态")
    if task.status not in ("PENDING", "PROCESSING"):
        raise BizError(f"当前状态不可取消（{task.status}）")
    task.status = "CANCELLED"
    task.progress = 0
    task.finished_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return ok(_task_to_dict(db, task), "已取消本次检测")


@router.delete("/tasks/{task_id}", summary="取消/删除任务")
def cancel_task(
    task_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("detection:create")),
):
    task = db.get(DetectionTask, task_id)
    if task is None:
        raise NotFoundError("任务不存在")
    # 只能取消/删除自己的任务；管理员可操作任意任务
    ensure_owner_or_admin(db, current, task.user_id, "检测任务")
    if task.status == "PROCESSING":
        task.status = "CANCELLED"
        db.commit()
        return ok(_task_to_dict(db, task), "已取消（本次推理结束后不再落库）")
    # 删除任务时一并清理结果引用的标注图文件
    annotated_urls = db.scalars(
        select(DetectionResult.annotated_image_url).where(
            DetectionResult.task_id == task.id, DetectionResult.annotated_image_url.is_not(None)
        )
    ).all()
    if annotated_urls:
        delete_files_by_urls(annotated_urls)
    db.delete(task)
    db.commit()
    return ok(None, "已删除")


@router.post("/quick-detect", summary="一键检测（上传即出结果，供摄像头拍照使用）")
async def quick_detect(
    file: UploadFile = File(...),
    source: str = Form("camera"),
    fruit_id: int | None = Form(None),
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("detection:create")),
):
    data = await read_upload_limited(file)
    record, duplicate = save_upload(
        db, data, file.filename or "camera.jpg", file.content_type, source, current.id
    )
    task = _insert_task(
        db,
        {
            "image_id": record.id,
            "fruit_id": fruit_id,
            "user_id": current.id,
            "status": "PENDING",
            "progress": 0,
        },
    )

    # 同步执行放到线程池，避免阻塞事件循环
    await asyncio.to_thread(run_task, task.id)
    db.expire_all()
    task = db.get(DetectionTask, task.id)
    item = _task_to_dict(db, task)
    item["results"] = _results_of(db, task.id)
    item["duplicate_image"] = duplicate
    return ok(item, "检测完成" if task.status == "SUCCESS" else "检测失败，请查看错误信息")


@router.post("/results/{result_id}/review", summary="人工复核/纠错检测结果")
def review_result(
    result_id: int,
    payload: ResultReviewRequest,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("detection:create")),
):
    """对单条检测结果进行人工复核：可修改等级、品种，并记录原因、复核人与复核时间。

    复核值单独存储，机器原始结果保持不变，供统计「人工纠错率」时对比。
    """
    row = db.get(DetectionResult, result_id)
    if row is None:
        raise NotFoundError("检测结果不存在")
    # 复核需作用于自己能看到的任务：操作员只能复核自己的任务，管理员不受限
    task = db.get(DetectionTask, row.task_id)
    if task is None:
        raise NotFoundError("检测任务不存在")
    ensure_owner_or_admin(db, current, task.user_id, "检测结果")
    if payload.reviewed_grade is not None:
        row.reviewed_grade = payload.reviewed_grade.strip() or None
    if payload.reviewed_fruit_name is not None:
        row.reviewed_fruit_name = payload.reviewed_fruit_name.strip() or None
    if payload.reviewed_fruit_code is not None:
        row.reviewed_fruit_code = payload.reviewed_fruit_code.strip() or None
    if payload.review_reason is not None:
        row.review_reason = payload.review_reason.strip() or None
    row.reviewed_by = current.id
    row.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    return ok(ResultOut.model_validate(row).model_dump(), "复核完成")