"""AI 引擎配置（全部可通过环境变量覆盖）。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env_bool(key: str, default: bool = False) -> bool:
    raw = os.getenv(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(key: str, default: float) -> float:
    try:
        return float(os.getenv(key, default))
    except (TypeError, ValueError):
        return default


def _env_int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key, default))
    except (TypeError, ValueError):
        return default


@dataclass
class EngineConfig:
    """推理引擎配置。DETECTOR_BACKEND=auto 时按可用依赖自动降级。"""

    detector_backend: str = field(default_factory=lambda: os.getenv("DETECTOR_BACKEND", "auto"))
    yolo_weights: str = field(default_factory=lambda: os.getenv("YOLO_WEIGHTS", "./model_weights/yolo11n.pt"))
    yolo_conf: float = field(default_factory=lambda: _env_float("YOLO_CONF", 0.35))
    yolo_iou: float = field(default_factory=lambda: _env_float("YOLO_IOU", 0.45))
    yolo_device: str = field(default_factory=lambda: os.getenv("YOLO_DEVICE", "auto"))
    max_detections: int = field(default_factory=lambda: _env_int("MAX_DETECTIONS", 20))

    # 百炼 VLM 兜底
    vlm_enabled: bool = field(default_factory=lambda: _env_bool("VLM_ENABLED", False))
    vlm_api_key: str = field(default_factory=lambda: os.getenv("DASHSCOPE_API_KEY", ""))
    vlm_base_url: str = field(
        default_factory=lambda: os.getenv(
            "DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"
        )
    )
    vlm_model: str = field(default_factory=lambda: os.getenv("VLM_MODEL", "qwen3-vl-plus"))
    vlm_timeout: int = field(default_factory=lambda: _env_int("VLM_TIMEOUT", 30))
    # 主检测器（YOLO/OpenCV）一个目标都没检出时，是否用 VLM 兜底识别品种。
    # 需同时配置 DASHSCOPE_API_KEY，否则自动跳过（只记一条告警）。
    vlm_fallback: bool = field(default_factory=lambda: _env_bool("VLM_FALLBACK", True))
    # 主检测器最高置信度低于该值时同样交给 VLM 复核（应对 YOLO 把梨认成橙子这类误判）；
    # 设为 0 表示只要检出目标就不再复核，设为 1 则每次都复核。
    vlm_fallback_min_conf: float = field(
        default_factory=lambda: _env_float("VLM_FALLBACK_MIN_CONF", 0.75)
    )

    # 尺寸标定：1 毫米对应多少像素，未标定时为 None
    px_per_mm: float | None = field(
        default_factory=lambda: _env_float("PX_PER_MM", 0) or None
    )

    # 单果/无目标时是否整图兜底评估
    fallback_whole_image: bool = field(default_factory=lambda: _env_bool("FALLBACK_WHOLE_IMAGE", True))

    # 从数据库读到的启用品种清单（动态注入 VLM 提示词），元素结构：
    # [{"fruit_code": "...", "fruit_name": "...", "aliases": [...]}]
    # 为空时回退到 shared.constants.DEFAULT_FRUITS。
    fruit_varieties: list[dict] = field(default_factory=list)