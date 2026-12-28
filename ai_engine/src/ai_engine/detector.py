"""目标检测：YOLO（需安装 ultralytics）/ OpenCV 传统视觉 / 百炼 VLM 兜底。

设计要点：
- 三种检测器实现同一 detect(image) 接口，由 build_detector 按配置与依赖可用性自动选择；
- YOLO 不可用时自动降级为 OpenCV 分割检测，保证系统始终可用（detector_fallback=True）；
- YOLO 只保留 COCO 中可用的水果类别（apple/orange/banana），其余目标丢弃。
"""

from __future__ import annotations

import importlib.util
import math
import os
from typing import Protocol

import cv2
import numpy as np

from .config import EngineConfig
from .types import BBox, Detection

# COCO 类别名 -> 系统水果编码
COCO_FRUIT_MAP = {
    "apple": "APPLE",
    "orange": "ORANGE",
    "banana": "BANANA",
}

# HSV 色相区间（OpenCV H: 0-179）-> 推断水果编码
def _fruit_code_by_hue(hue: float) -> tuple[str, str]:
    """返回 (fruit_code, color_name)。仅用于 OpenCV 兜底检测的粗略推断。"""
    if hue < 10 or hue >= 160:
        return "APPLE", "红色"
    if hue < 22:
        return "ORANGE", "橙色"
    if hue < 35:
        return "BANANA", "黄色"
    if hue < 85:
        return "APPLE", "绿色"
    return "APPLE", "混合色"


class BaseDetector(Protocol):
    name: str

    def detect(self, image: np.ndarray) -> list[Detection]: ...


class OpenCVDetector:
    """基于 HSV 前景分割 + 轮廓几何的传统视觉检测，零训练、零额外依赖。"""

    name = "opencv"

    def __init__(
        self,
        min_area_ratio: float = 0.004,
        max_area_ratio: float = 0.90,
        min_circularity: float = 0.50,
        max_detections: int = 20,
    ) -> None:
        self.min_area_ratio = min_area_ratio
        self.max_area_ratio = max_area_ratio
        self.min_circularity = min_circularity
        self.max_detections = max_detections

    def detect(self, image: np.ndarray) -> list[Detection]:
        h, w = image.shape[:2]
        img_area = float(h * w)
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        _, s, v = cv2.split(hsv)

        # 前景：饱和度较高且不过暗（水果通常比背景更“有色”）
        mask = (((s > 55) & (v > 35)).astype(np.uint8)) * 255

        # 若前景过少，退化为 Otsu 灰度阈值，避免纯色背景下漏检
        if mask.sum() / 255.0 < img_area * 0.005:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        # 开运算断开相邻目标的细小粘连；闭运算只做 1 次，避免把相切水果重新连通
        kernel = np.ones((5, 5), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=2)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=1)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        detections: list[Detection] = []
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < img_area * self.min_area_ratio or area > img_area * self.max_area_ratio:
                continue
            perimeter = cv2.arcLength(contour, True)
            if perimeter <= 0:
                continue
            circularity = 4.0 * math.pi * area / (perimeter**2)

            if circularity >= self.min_circularity:
                candidates = [(cv2.boundingRect(contour), min(0.95, 0.50 + 0.45 * circularity))]
            else:
                # 圆度不足：多半是多个水果粘连成一个轮廓，用距离变换峰值拆分
                split_boxes = self._split_contour(mask, contour)
                if len(split_boxes) > 1:
                    candidates = [(box, 0.62) for box in split_boxes]
                else:
                    candidates = [(cv2.boundingRect(contour), 0.45)]

            for (x, y, bw, bh), confidence in candidates:
                # 用内切椭圆统计该目标自身的主色相（避免粘连框颜色被平均）
                inner = np.zeros((h, w), np.uint8)
                cv2.ellipse(
                    inner,
                    (int(x + bw / 2), int(y + bh / 2)),
                    (max(1, int(bw * 0.42)), max(1, int(bh * 0.42))),
                    0,
                    0,
                    360,
                    255,
                    -1,
                )
                mean_hsv = cv2.mean(hsv, mask=inner) if inner.any() else (0.0, 0.0, 0.0, 0.0)
                hue = float(mean_hsv[0])
                fruit_code, _ = _fruit_code_by_hue(hue)
                detections.append(
                    Detection(
                        bbox=BBox(int(x), int(y), int(x + bw), int(y + bh)),
                        class_name=fruit_code.lower(),
                        confidence=float(confidence),
                        fruit_code=fruit_code,
                    )
                )

        detections.sort(key=lambda d: d.bbox.area, reverse=True)
        return detections[: self.max_detections]

    @staticmethod
    def _split_contour(mask: np.ndarray, contour: np.ndarray) -> list[tuple[int, int, int, int]]:
        """距离变换 + 局部极大峰：把相切/粘连的目标拆成多个近圆形候选框。"""
        x, y, w, h = cv2.boundingRect(contour)
        if w < 20 or h < 20:
            return []
        local = np.zeros((h, w), np.uint8)
        shifted = (contour - np.array([[x, y]])).astype(np.int32)
        cv2.drawContours(local, [shifted], -1, 255, -1)
        dist = cv2.distanceTransform(local, cv2.DIST_L2, 5)
        peak = float(dist.max())
        if peak <= 1.0:
            return []
        peaks = (dist > peak * 0.55).astype(np.uint8)
        count, _labels, stats, centroids = cv2.connectedComponentsWithStats(peaks, 8)
        boxes: list[tuple[int, int, int, int]] = []
        for index in range(1, count):
            if stats[index, cv2.CC_STAT_AREA] < 30:
                continue
            px, py = centroids[index]
            radius = float(dist[int(py), int(px)]) * 1.10
            x1 = max(0, int(px - radius))
            y1 = max(0, int(py - radius))
            x2 = min(w, int(px + radius))
            y2 = min(h, int(py + radius))
            if x2 - x1 < 12 or y2 - y1 < 12:
                continue
            boxes.append((x1 + x, y1 + y, x2 - x1, y2 - y1))
        return boxes


class YoloDetector:
    """YOLO 目标检测（ultralytics）。权重为 COCO 预训练时天然支持 apple/orange/banana。"""

    name = "yolo"

    def __init__(self, config: EngineConfig) -> None:
        from ultralytics import YOLO  # 延迟导入，未安装时不触发

        self.config = config
        self.model = YOLO(config.yolo_weights)
        self.device = None if config.yolo_device in {"auto", ""} else config.yolo_device
        self.model_version = os.path.basename(config.yolo_weights)

    def detect(self, image: np.ndarray) -> list[Detection]:
        results = self.model.predict(
            image,
            conf=self.config.yolo_conf,
            iou=self.config.yolo_iou,
            device=self.device,
            max_det=self.config.max_detections,
            verbose=False,
        )
        detections: list[Detection] = []
        for result in results:
            names = result.names
            for box in result.boxes:
                cls_id = int(box.cls[0])
                class_name = str(names.get(cls_id, "")).lower()
                if class_name not in COCO_FRUIT_MAP:
                    continue
                x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
                detections.append(
                    Detection(
                        bbox=BBox(x1, y1, x2, y2),
                        class_name=class_name,
                        confidence=float(box.conf[0]),
                        fruit_code=COCO_FRUIT_MAP[class_name],
                    )
                )
        detections.sort(key=lambda d: d.confidence, reverse=True)
        return detections[: self.config.max_detections]


class VLMBackedDetector:
    """组合检测器：主检测器无结果时用 VLM 兜底识别品种。

    - 主检测器（YOLO/OpenCV）检出目标时直接返回，不产生额外开销；
    - 主检测器一个目标都没检出（或全部被类别过滤）时才调用 VLM；
    - VLM 调用失败只记录 last_error，由 pipeline 转成 warning，不影响任务完成。
    """

    def __init__(self, primary: BaseDetector, vlm: BaseDetector, config: EngineConfig) -> None:
        self.primary = primary
        self.vlm = vlm
        self.config = config
        self.name = primary.name
        self.combo_name = f"{primary.name}+vlm"
        self.last_backend = primary.name
        self.last_error = ""
        self.fallback_used = False

    def set_varieties(self, items: list[dict] | None) -> None:
        """动态注入数据库启用品种清单（转发给 VLM 兜底检测器）。"""
        setter = getattr(self.vlm, "set_varieties", None)
        if callable(setter):
            try:
                setter(items)
            except Exception as exc:  # 注入失败只记录警告，不打断任务
                self.last_error = f"品种库注入失败: {exc}"[:200]

    def detect(self, image: np.ndarray) -> list[Detection]:
        self.fallback_used = False
        self.last_error = ""
        self.fallback_reason = ""
        detections = self.primary.detect(image)
        best_conf = max((d.confidence for d in detections), default=0.0)
        # 主检测器有把握时不打扰 VLM：零额外调用
        if detections and best_conf >= self.config.vlm_fallback_min_conf:
            self.last_backend = self.primary.name
            return detections
        try:
            fallback = self.vlm.detect(image)
        except Exception as exc:  # 网络/鉴权/额度等异常都不应打断检测任务
            self.last_error = f"{type(exc).__name__}: {exc}"[:200]
            self.last_backend = self.primary.name
            return detections
        if not fallback:
            # VLM 也没给出结果时保留主检测器的（可能是低置信度的）结果
            self.last_backend = self.primary.name
            return detections
        self.fallback_used = True
        self.last_backend = self.combo_name
        self.fallback_reason = (
            "主检测器未检出水果" if not detections else f"主检测器置信度偏低（{best_conf:.2f}）"
        )
        return fallback[: self.config.max_detections]


def _wrap_with_vlm_fallback(
    detector: BaseDetector, config: EngineConfig, warnings: list[str]
) -> BaseDetector:
    """按配置给主检测器套一层 VLM 兜底；不可用时就原样返回。"""
    if detector.name == "vlm" or not config.vlm_fallback:
        return detector
    from .vlm import VLMDetector, vlm_available

    if not vlm_available(config):
        warnings.append("VLM 兜底未启用：未配置 DASHSCOPE_API_KEY 或未安装 openai")
        return detector
    try:
        vlm = VLMDetector(config)
    except Exception as exc:
        warnings.append(f"VLM 兜底初始化失败：{exc}")
        return detector
    warnings.append("已启用 VLM 兜底：主检测器未检出水果时调用 VLM 识别品种")
    return VLMBackedDetector(detector, vlm, config)


def _ultralytics_available() -> bool:
    try:
        return importlib.util.find_spec("ultralytics") is not None
    except (ImportError, ValueError):
        return False


def build_detector(config: EngineConfig) -> tuple[BaseDetector, bool, list[str]]:
    """构建检测器。返回 (detector, 是否降级到 OpenCV, 警告列表)。

    VLM_FALLBACK 开启且配置了 DASHSCOPE_API_KEY 时，会在主检测器外再套一层
    VLM 兜底（仅在主检测器一个目标都没检出时调用，见 VLMBackedDetector）。
    """
    warnings: list[str] = []
    backend = config.detector_backend.lower()

    if backend == "vlm":
        from .vlm import VLMDetector

        return VLMDetector(config), False, ["使用阿里百炼 VLM 作为检测后端"]

    detector: BaseDetector | None = None
    degraded = False
    if backend in {"auto", "yolo"}:
        weights_exist = os.path.exists(config.yolo_weights)
        if _ultralytics_available() and weights_exist:
            try:
                detector = YoloDetector(config)
            except Exception as exc:  # 权重损坏、CUDA 不可用等
                warnings.append(f"YOLO 加载失败，已回退 OpenCV：{exc}")
                if backend == "yolo":
                    raise
        else:
            missing = []
            if not _ultralytics_available():
                missing.append("未安装 ultralytics（uv sync --extra yolo）")
            if not weights_exist:
                missing.append(f"权重文件不存在：{config.yolo_weights}")
            warnings.append("YOLO 不可用，已回退 OpenCV 传统视觉：" + "；".join(missing))

    if detector is None:
        detector = OpenCVDetector(max_detections=config.max_detections)
        degraded = True

    return _wrap_with_vlm_fallback(detector, config, warnings), degraded, warnings