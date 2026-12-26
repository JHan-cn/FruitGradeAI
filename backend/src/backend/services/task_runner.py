"""检测任务执行器：读取图片 -> 调用 AI 引擎 -> 落库结果。

同步实现（单机默认）；CELERY_ENABLED=true 时由 Celery worker 调用同一函数，
保证单机演示与异步部署共用一套执行逻辑。
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

from loguru import logger
from sqlalchemy import select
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
from backend.storage import get_storage, read_image_bytes


def _now() -> datetime:
    return datetime.now(timezone.utc)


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


def run_task(task_id: int) -> None:
    """执行一个检测任务（幂等：已成功的任务不重复执行）。"""
    from ai_engine import EngineConfig, get_pipeline

    db = SessionLocal()
    started = time.perf_counter()
    try:
        task = db.get(DetectionTask, task_id)
        if task is None:
            logger.warning("任务不存在：{}", task_id)
            return
        if task.status == "SUCCESS":
            return

        task.status = "PROCESSING"
        task.progress = 20
        task.started_at = _now()
        db.commit()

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

        fruit_names = {
            f.fruit_code: f.fruit_name for f in db.scalars(select(FruitInfo)).all()
        }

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
        )
        pipeline = get_pipeline(config)

        task.progress = 45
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

        task.progress = 80
        db.commit()

        # 标注图落盘
        annotated_url = None
        if result.annotated_jpeg:
            key, url = get_storage().save(
                result.annotated_jpeg, f"annotated_{image.image_no}.jpg"
            )
            annotated_url = url

        # 清理旧结果（重试场景）
        for old in db.scalars(select(DetectionResult).where(DetectionResult.task_id == task.id)).all():
            db.delete(old)

        model = db.scalar(
            select(AiModel).where(AiModel.backend == result.backend, AiModel.model_type == "detection")
        )

        # 整图兜底（多为非水果图片）不写入分级结果，避免伪造评级进入库与统计
        result_rows = [] if result.whole_image_fallback else result.fruits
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
                    task_id=task.id,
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
                task_id=task.id,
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

        task.status = _final_status(result)
        task.progress = 100
        task.finished_at = _now()
        task.error_message = None
        db.commit()
        logger.info(
            "任务 {} 完成：状态={}，{} 个目标，backend={}，耗时 {:.0f}ms",
            task.task_no,
            task.status,
            len(result.fruits),
            result.backend,
            result.elapsed_ms,
        )
    except Exception as exc:
        db.rollback()
        logger.exception("任务 {} 执行失败", task_id)
        task = db.get(DetectionTask, task_id)
        if task:
            task.status = "FAILED"
            task.progress = 100
            task.error_message = str(exc)[:500]
            task.finished_at = _now()
            db.add(ModelInferenceLog(task_id=task.id, success=0, error_message=str(exc)[:500]))
            db.commit()
    finally:
        db.close()
        logger.debug("任务 {} 总耗时 {:.0f}ms", task_id, (time.perf_counter() - started) * 1000)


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