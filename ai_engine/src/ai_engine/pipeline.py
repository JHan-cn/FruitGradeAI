"""推理管线：检测 -> 特征提取 -> 缺陷分析 -> 分级 -> 结果图绘制。"""

from __future__ import annotations

import os
import threading
import time

import cv2
import numpy as np

from shared.constants import DEFAULT_FRUITS, MAX_IMAGE_SIDE

from .classifier import SpeciesClassifier
from .config import EngineConfig
from .defect_detector import DefectDetector
from .detector import build_detector
from .feature_extractor import FeatureExtractor
from .grading_engine import GradeRule, GradingEngine
from .types import BBox, FruitResult, PipelineResult

_FONT_CANDIDATES = [
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/simhei.ttf",
]


def _load_font(size: int):
    from PIL import ImageFont

    for path in _FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


class FruitGradingPipeline:
    """全流程推理对象。模型常驻内存，仅在进程启动时加载一次。"""

    def __init__(self, config: EngineConfig | None = None) -> None:
        self.config = config or EngineConfig()
        self.detector, self.detector_fallback, self.warnings = build_detector(self.config)
        self.extractor = FeatureExtractor(self.config.px_per_mm)
        self.defect_detector = DefectDetector()
        self.classifier = SpeciesClassifier()
        self.grader = GradingEngine()
        self.fruit_names = {item["fruit_code"]: item["fruit_name"] for item in DEFAULT_FRUITS}

    # ---------- 对外接口 ----------
    def set_varieties(self, items: list[dict] | None) -> None:
        """动态注入数据库启用品种清单（转发给支持它的检测器，如 VLM 兜底）。

        缓存复用同一 pipeline 实例时，新启用/停用品种也能在下一次任务立即生效；
        检测器不支持动态注入时静默跳过，不影响任务执行。
        """
        setter = getattr(self.detector, "set_varieties", None)
        if callable(setter):
            setter(items)

    def run_bytes(
        self,
        image_bytes: bytes,
        rule_config: dict | None = None,
        fruit_names: dict[str, str] | None = None,
    ) -> PipelineResult:
        image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("图片解码失败，请确认文件格式为 JPG/PNG/WEBP")
        return self.run_array(image, rule_config=rule_config, fruit_names=fruit_names)

    def run_array(
        self,
        image: np.ndarray,
        rule_config: dict | None = None,
        fruit_names: dict[str, str] | None = None,
    ) -> PipelineResult:
        started = time.perf_counter()
        image = self._resize(image)
        height, width = image.shape[:2]
        names = {**self.fruit_names, **(fruit_names or {})}
        result = PipelineResult(
            backend=self.detector.name,
            detector_fallback=self.detector_fallback,
            image_width=width,
            image_height=height,
            warnings=list(self.warnings),
        )

        detections = self.detector.detect(image)
        rule = GradeRule.from_config(rule_config or {})

        # 组合检测器（VLM 兜底）会回报本次实际用到的后端与失败原因
        last_backend = getattr(self.detector, "last_backend", None)
        if last_backend:
            result.backend = last_backend
        vlm_error = getattr(self.detector, "last_error", "")
        if detections and getattr(self.detector, "fallback_used", False):
            reason = getattr(self.detector, "fallback_reason", "") or "主检测器未检出水果"
            result.warnings.append(f"{reason}，已由 VLM 兜底识别（{len(detections)} 个目标）")

        if not detections:
            if vlm_error:
                result.warnings.append(f"VLM 兜底调用失败，已跳过：{vlm_error}")
            if not self.config.fallback_whole_image:
                result.elapsed_ms = (time.perf_counter() - started) * 1000
                result.annotated_jpeg = self._annotate(image, [])
                return result
            # 兜底：未检出目标时按整图评估，保证流程可用（会标记 warning）
            from .types import Detection

            detections = [Detection(BBox(0, 0, width, height), "whole_image", 0.30, None)]
            result.whole_image_fallback = True
            result.warnings.append("未检测到水果目标，已按整图兜底评估，请确认图片内容")

        fruits: list[FruitResult] = []
        for detection in detections:
            bbox = detection.bbox
            features = self.extractor.extract(image, bbox)
            defect_info = self.defect_detector.detect(image, bbox)

            fruit_code = detection.fruit_code
            confidence = detection.confidence
            cls = self.classifier.classify(image, bbox)
            if cls is not None:
                fruit_code, cls_conf = cls
                confidence = max(confidence, cls_conf)

            # 库外品种：保留大模型推测的名称并标记待入库，而不是当成「未知/未检出」
            proposed_name = None
            proposed_en = getattr(detection, "proposed_en", None)
            proposed_category = getattr(detection, "proposed_category", None)
            unregistered = False
            if fruit_code:
                fruit_name = names.get(fruit_code, names.get("UNKNOWN", "未知水果"))
            elif detection.class_name and detection.class_name not in ("whole_image", "unknown"):
                fruit_name = detection.class_name
                unregistered = True
                proposed_name = detection.class_name
            else:
                fruit_name = names.get("UNKNOWN", "未知水果")

            grade = self.grader.evaluate(
                features, defect_info, rule, image_area_px=width * height
            )
            fruits.append(
                FruitResult(
                    bbox=bbox.as_list(),
                    fruit_code=fruit_code,
                    fruit_name=fruit_name,
                    confidence=float(confidence),
                    features=features,
                    defect_info=defect_info,
                    grade_result=grade,
                    unregistered=unregistered,
                    proposed_name=proposed_name,
                    proposed_en=proposed_en,
                    proposed_category=proposed_category,
                )
            )

        result.fruits = fruits
        result.elapsed_ms = (time.perf_counter() - started) * 1000
        result.annotated_jpeg = self._annotate(image, fruits)
        return result

    # ---------- 内部 ----------
    @staticmethod
    def _resize(image: np.ndarray) -> np.ndarray:
        height, width = image.shape[:2]
        longest = max(height, width)
        if longest <= MAX_IMAGE_SIDE:
            return image
        scale = MAX_IMAGE_SIDE / float(longest)
        return cv2.resize(image, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA)

    def _annotate(self, image: np.ndarray, fruits: list[FruitResult]) -> bytes:
        from PIL import Image, ImageDraw

        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        canvas = Image.fromarray(rgb)
        draw = ImageDraw.Draw(canvas)
        base = max(image.shape[:2])
        font_size = max(14, int(base * 0.022))
        font = _load_font(font_size)

        grade_colors = {
            "特级": (22, 163, 74),
            "一级": (37, 99, 235),
            "二级": (234, 88, 12),
            "三级": (220, 38, 38),
        }
        for fruit in fruits:
            x1, y1, x2, y2 = fruit.bbox
            color = grade_colors.get(fruit.grade_result.grade, (100, 116, 139))
            draw.rectangle([x1, y1, x2, y2], outline=color, width=max(2, int(base * 0.003)))
            label = f"{fruit.fruit_name} {fruit.grade_result.grade} {fruit.grade_result.score:.1f}"
            text_box = draw.textbbox((0, 0), label, font=font)
            tw, th = text_box[2] - text_box[0], text_box[3] - text_box[1]
            pad = 4
            ty = max(0, y1 - th - pad * 2)
            draw.rectangle([x1, ty, x1 + tw + pad * 2, ty + th + pad * 2], fill=color)
            draw.text((x1 + pad, ty + pad - text_box[1]), label, fill=(255, 255, 255), font=font)

        output = cv2.cvtColor(np.array(canvas), cv2.COLOR_RGB2BGR)
        ok, buffer = cv2.imencode(".jpg", output, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
        return buffer.tobytes() if ok else b""

    @property
    def model_version(self) -> str:
        if self.detector.name == "yolo":
            return f"yolo:{os.path.basename(self.config.yolo_weights)}"
        if self.detector.name == "vlm":
            return f"vlm:{self.config.vlm_model}"
        return f"opencv:{cv2.__version__}"


_pipelines: dict[tuple[str, bool, bool], FruitGradingPipeline] = {}
_pipeline_lock = threading.Lock()


def get_pipeline(config: EngineConfig | None = None) -> FruitGradingPipeline:
    """进程内按「检测后端 + 大模型兜底开关」缓存，避免重复加载模型。

    不同模型选择（自动 / 仅 YOLO / 仅大模型 / 仅 OpenCV）各自独立的实例，
    避免第二个任务复用第一个任务的检测器导致模型选择不生效。
    """
    config = config or EngineConfig()
    key = (str(config.detector_backend).lower(), bool(config.vlm_fallback), bool(config.vlm_enabled))
    with _pipeline_lock:
        pipeline = _pipelines.get(key)
        if pipeline is None:
            pipeline = FruitGradingPipeline(config)
            _pipelines[key] = pipeline
        return pipeline