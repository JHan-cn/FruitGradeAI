"""检测任务执行器：读取图片 -> 调用 AI 引擎 -> 落库结果。

同步实现（单机默认）；CELERY_ENABLED=true 时由 Celery worker 调用同一函数，
保证单机演示与异步部署共用一套执行逻辑。

状态约定：
- 领取任务用「PENDING -> PROCESSING」条件更新，避免重复执行，已取消的任务不会被启动；
- 最终状态用条件更新（WHERE status='PROCESSING'）写入：推理期间被取消的任务保持 CANCELLED，
  本次结果不落库、新生成的标注图也会删掉；
- 进程重启后遗留的 PENDING/PROCESSING 任务由 start_recovered_tasks() 重置并重新派发。
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

from loguru import logger
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.config import settings
from backend.db import SessionLocal
from backend.models import (
    AiModel,
    DetectionResult,
    DetectionTask,
    FruitGradeRule,
    FruitInfo,
    ImageRecord,
    ModelInferenceLog,
)
from backend.services.storage_cleanup import delete_files_by_urls
from backend.storage import get_storage, read_image_bytes


def _now() -> datetime:
    return datetime.now(timezone.utc)


_SLOTS_LOCK = threading.Lock()
_SLOTS: threading.BoundedSemaphore | None = None


def _inference_slots() -> threading.BoundedSemaphore:
    """进程内推理并发槽位（上限 MAX_CONCURRENT_TASKS，默认 2）。"""
    global _SLOTS
    with _SLOTS_LOCK:
        if _SLOTS is None:
            _SLOTS = threading.BoundedSemaphore(max(1, settings.max_concurrent_tasks))
        return _SLOTS


def _readable_error(exc: Exception) -> str:
    """把常见的推理异常翻译成用户能看懂的中文提示；原始异常仍写进推理日志表。"""
    text = str(exc) or exc.__class__.__name__
    lowered = text.lower()
    if "timeout" in lowered or "timed out" in lowered:
        return (
            f"大模型推理超时：超过 {settings.vlm_timeout} 秒仍未返回结果。"
            "可稍后重试；若经常超时，建议改用「仅 YOLO」或「自动」模型。"
        )
    if "rate limit" in lowered or "429" in text:
        return "大模型接口触发限流（429）：请稍后重试，批量检测建议分批提交。"
    if "api key" in lowered or "401" in text or "unauthorized" in lowered:
        return "大模型接口鉴权失败：请检查 DASHSCOPE_API_KEY 配置。"
    return text[:500]


def _pick_rule(db: Session, task: DetectionTask) -> FruitGradeRule | None:
    if task.rule_id:
        rule = db.get(FruitGradeRule, task.rule_id)
        if rule:
            return rule
    if task.fruit_id:
        return db.scalar(
            select(FruitGradeRule)
            .where(FruitGradeRule.fruit_id == task.fruit_id, FruitGradeRule.status == 1)
            .order_by(FruitGradeRule.is_default.desc(), FruitGradeRule.id.desc())
        )
    # 既没指定规则也没指定品种（如自动识别到库外品种）时返回 None，
    # 由评分引擎使用内置默认权重/阈值；不能随便拿一条其他品种的规则来套用。
    return None


def _detector_override(detector: str | None, settings) -> dict:
    """把任务的模型选择翻译成 EngineConfig 覆盖项；auto 沿用环境配置（YOLO + 大模型兜底）。"""
    mode = (detector or "auto").lower()
    if mode == "yolo":
        return {"detector_backend": "yolo", "vlm_fallback": False}
    if mode == "opencv":
        return {"detector_backend": "opencv", "vlm_fallback": False}
    if mode == "vlm":
        if not (settings.dashscope_api_key or "").strip():
            logger.warning("任务选择「仅大模型」但未配置 DASHSCOPE_API_KEY，回退自动模式")
            return {}
        return {"detector_backend": "vlm", "vlm_enabled": True, "vlm_fallback": False}
    return {}


def _final_status(result) -> str:
    """未检出水果（整图兜底，多为非水果图片）记为 SKIPPED，避免伪装成成功。"""
    return "SKIPPED" if getattr(result, "whole_image_fallback", False) else "SUCCESS"


def _task_still_processing(db: Session, task_id: int) -> bool:
    return db.scalar(select(DetectionTask.status).where(DetectionTask.id == task_id)) == "PROCESSING"


def run_task(task_id: int) -> None:
    """执行一个检测任务（幂等：已成功/已取消/已被领取的任务不重复执行）。"""
    from ai_engine import EngineConfig, get_pipeline

    # 并发限流：拿不到槽位就在这里排队，任务状态保持 PENDING（领取发生在拿到槽位之后），
    # 避免批量提交时多路大模型调用互相抢额度、把等待时间越拉越长。
    slots = _inference_slots()
    wait_from = time.perf_counter()
    slots.acquire()
    waited_ms = (time.perf_counter() - wait_from) * 1000
    if waited_ms >= 500:
        logger.info(
            "任务 {} 排队 {:.1f}s 后取得推理槽位（并发上限 {}）",
            task_id,
            waited_ms / 1000,
            settings.max_concurrent_tasks,
        )

    db = SessionLocal()
    started = time.perf_counter()
    annotated_url: str | None = None
    task_no = str(task_id)
    try:
        task = db.get(DetectionTask, task_id)
        if task is None:
            logger.warning("任务不存在：{}", task_id)
            return
        if task.status in {"SUCCESS", "CANCELLED"}:
            return
        task_no = task.task_no

        # 原子领取：只有 PENDING 才能进入 PROCESSING，重复触发时只有一个线程生效
        claimed = db.execute(
            update(DetectionTask)
            .where(DetectionTask.id == task_id, DetectionTask.status == "PENDING")
            .values(status="PROCESSING", progress=20, started_at=_now(), finished_at=None, error_message=None)
            .execution_options(synchronize_session=False)
        )
        db.commit()
        if claimed.rowcount == 0:
            logger.info("任务 {} 跳过执行：当前状态已不是 PENDING（已取消/已执行/被其他线程领取）", task_id)
            return
        db.expire_all()
        task = db.get(DetectionTask, task_id)
        if task is None:
            return

        image = db.get(ImageRecord, task.image_id)
        if image is None:
            raise RuntimeError("图片记录不存在")

        rule = _pick_rule(db, task)
        rule_config = {}
        if rule:
            rule_config = {
                "name": rule.rule_name,
                "version": rule.version,
                "weights": rule.weights,
                "thresholds": rule.thresholds,
                "size_range": rule.size_range,
            }

        fruit_names = {f.fruit_code: f.fruit_name for f in db.scalars(select(FruitInfo)).all()}

        # 启用的品种清单（动态注入 VLM 提示词，库外品种识别闭环）
        varieties = [
            {"fruit_code": f.fruit_code, "fruit_name": f.fruit_name, "aliases": f.aliases or []}
            for f in db.scalars(select(FruitInfo).where(FruitInfo.status == 1)).all()
        ]

        override = _detector_override(getattr(task, "detector", None), settings)
        config = EngineConfig(
            detector_backend=override.get("detector_backend", settings.detector_backend),
            yolo_weights=settings.yolo_weights,
            yolo_conf=settings.yolo_conf,
            yolo_iou=settings.yolo_iou,
            yolo_device=settings.yolo_device,
            max_detections=settings.max_detections,
            vlm_enabled=override.get("vlm_enabled", settings.vlm_enabled),
            vlm_fallback=override.get("vlm_fallback", settings.vlm_fallback),
            vlm_fallback_min_conf=settings.vlm_fallback_min_conf,
            vlm_api_key=settings.dashscope_api_key,
            vlm_base_url=settings.dashscope_base_url,
            vlm_model=settings.vlm_model,
            vlm_timeout=settings.vlm_timeout,
            px_per_mm=settings.px_per_mm or None,
            fallback_whole_image=settings.fallback_whole_image,
            fruit_varieties=varieties,
        )
        pipeline = get_pipeline(config)
        # 缓存复用已构建的 pipeline 时同样推入最新品种清单
        pipeline.set_varieties(varieties)

        db.execute(
            update(DetectionTask)
            .where(DetectionTask.id == task_id, DetectionTask.status == "PROCESSING")
            .values(progress=45)
            .execution_options(synchronize_session=False)
        )
        db.commit()

        data = read_image_bytes(image.storage_path)
        result = pipeline.run_bytes(data, rule_config=rule_config, fruit_names=fruit_names)

        # 已采纳进品种库的品种：把同名结果回填编码，避免下次仍判为「未入库」
        if result.fruits:
            code_by_name = {
                f.fruit_name: f.fruit_code for f in db.scalars(select(FruitInfo)).all() if f.fruit_name
            }
            for fruit in result.fruits:
                if not fruit.fruit_code and fruit.fruit_name in code_by_name:
                    fruit.fruit_code = code_by_name[fruit.fruit_name]
                    fruit.unregistered = False
                    fruit.proposed_name = None
                    fruit.proposed_en = None
                    fruit.proposed_category = None

        # 推理期间可能被取消：落库前确认仍是 PROCESSING
        if not _task_still_processing(db, task_id):
            logger.info("任务 {} 在推理期间被取消，丢弃本次结果", task_no)
            return

        # 整图兜底（多为非水果图片）不写入分级结果，避免伪造评级进入库与统计
        result_rows = [] if result.whole_image_fallback else result.fruits

        # 旧结果（重试场景）：记录旧标注图 URL，待新结果提交成功后再删旧文件
        old_rows = db.scalars(select(DetectionResult).where(DetectionResult.task_id == task_id)).all()
        old_annotated = {row.annotated_image_url for row in old_rows if row.annotated_image_url}
        for old in old_rows:
            db.delete(old)

        # 标注图落盘：仅当有结果时生成，避免 SKIPPED 任务留下没人引用的孤儿文件
        if result.annotated_jpeg and result_rows:
            _, annotated_url = get_storage().save(result.annotated_jpeg, f"annotated_{image.image_no}.jpg")

        model = db.scalar(
            select(AiModel).where(AiModel.backend == result.backend, AiModel.model_type == "detection")
        )

        for index, fruit in enumerate(result_rows):
            detail = fruit.grade_result.to_dict()
            if getattr(fruit, "unregistered", False):
                # 记录大模型推测信息，供「采纳为新品种」使用
                detail["proposed"] = {
                    "name": fruit.proposed_name,
                    "en": fruit.proposed_en,
                    "category": fruit.proposed_category,
                }
            db.add(
                DetectionResult(
                    task_id=task_id,
                    fruit_index=index,
                    bbox=fruit.bbox,
                    fruit_code=fruit.fruit_code,
                    fruit_name=fruit.fruit_name,
                    confidence=fruit.confidence,
                    grade=fruit.grade_result.grade,
                    score=fruit.grade_result.score,
                    features=fruit.features.to_dict(),
                    defect_info=fruit.defect_info.to_dict(),
                    grading_detail=detail,
                    model_id=model.id if model else None,
                    rule_id=rule.id if rule else None,
                    annotated_image_url=annotated_url,
                )
            )

        db.add(
            ModelInferenceLog(
                model_id=model.id if model else None,
                task_id=task_id,
                input_ref=image.storage_path,
                output_summary={
                    "backend": result.backend,
                    "count": len(result.fruits),
                    "fallback": result.detector_fallback,
                },
                cost_ms=int(result.elapsed_ms),
                success=1,
            )
        )

        final_status = _final_status(result)
        # 条件更新最终状态：期间被取消（状态不再是 PROCESSING）时本事务整体回滚，结果不落库
        finished = db.execute(
            update(DetectionTask)
            .where(DetectionTask.id == task_id, DetectionTask.status == "PROCESSING")
            .values(status=final_status, progress=100, finished_at=_now(), error_message=None)
            .execution_options(synchronize_session=False)
        )
        if finished.rowcount == 0:
            db.rollback()
            if annotated_url:
                delete_files_by_urls([annotated_url])
            logger.info("任务 {} 已取消，本次结果不落库", task_no)
            return
        db.commit()

        # 新结果已生效，再清理上一轮（重试前）遗留的旧标注图
        stale = old_annotated - ({annotated_url} if annotated_url else set())
        if stale:
            delete_files_by_urls(stale)

        logger.info(
            "任务 {} 完成：状态={}，{} 个目标，backend={}，耗时 {:.0f}ms",
            task_no,
            final_status,
            len(result.fruits),
            result.backend,
            result.elapsed_ms,
        )
    except Exception as exc:
        db.rollback()
        logger.exception("任务 {} 执行失败", task_id)
        try:
            if annotated_url:
                delete_files_by_urls([annotated_url])
            failed = db.execute(
                update(DetectionTask)
                .where(DetectionTask.id == task_id, DetectionTask.status == "PROCESSING")
                .values(
                    status="FAILED",
                    progress=100,
                    error_message=_readable_error(exc),
                    finished_at=_now(),
                )
                .execution_options(synchronize_session=False)
            )
            if failed.rowcount:
                db.add(ModelInferenceLog(task_id=task_id, success=0, error_message=str(exc)[:500]))
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("任务 {} 失败状态写入异常", task_id)
    finally:
        db.close()
        slots.release()
        logger.debug("任务 {} 总耗时 {:.0f}ms", task_id, (time.perf_counter() - started) * 1000)


def recover_unfinished_tasks() -> list[int]:
    """把进程重启后遗留的未完成任务重置为 PENDING，返回待重新派发的任务 ID 列表。

    - PENDING：创建后依赖进程内后台任务执行，进程退出会丢；
    - PROCESSING：执行线程随进程结束已死亡，不重置会永久卡在 PROCESSING。
    """
    db = SessionLocal()
    try:
        task_ids = list(
            db.scalars(
                select(DetectionTask.id).where(DetectionTask.status.in_(["PENDING", "PROCESSING"]))
            ).all()
        )
        if not task_ids:
            return []
        db.execute(
            update(DetectionTask)
            .where(DetectionTask.id.in_(task_ids), DetectionTask.status.in_(["PENDING", "PROCESSING"]))
            .values(status="PENDING", progress=0, started_at=None, finished_at=None, error_message=None)
            .execution_options(synchronize_session=False)
        )
        db.commit()
        logger.info("启动恢复：重置 {} 个未完成任务 {}", len(task_ids), task_ids)
        return task_ids
    finally:
        db.close()


def start_recovered_tasks() -> None:
    """启动时调用：恢复遗留的未完成任务并重新派发（默认进程内线程，Celery 开启时走队列）。"""
    task_ids = recover_unfinished_tasks()
    for task_id in task_ids:
        if settings.celery_enabled:
            dispatch_task(task_id)
        else:
            threading.Thread(
                target=run_task, args=(task_id,), daemon=True, name=f"recover-task-{task_id}"
            ).start()


def dispatch_task(task_id: int) -> None:
    """根据配置选择执行方式：Celery 或进程内线程。"""
    if settings.celery_enabled:
        try:
            from backend.workers.tasks import execute_detection_task

            execute_detection_task.delay(task_id)
            return
        except Exception as exc:  # Celery 不可用时回退同步
            logger.warning("Celery 投递失败，改为进程内执行：{}", str(exc)[:160])
    run_task(task_id)