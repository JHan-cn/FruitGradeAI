"""阿里百炼 VLM 检测器（可选）。

两种用法：
1. DETECTOR_BACKEND=vlm：完全用 VLM 代替目标检测；
2. VLM_FALLBACK=true 且配置 DASHSCOPE_API_KEY：作为主检测器（YOLO/OpenCV）的兜底，
   主检测器一个目标都没检出时由 detector.VLMBackedDetector 调用本类识别品种。


可识别品种清单默认由 shared.constants.DEFAULT_FRUITS 生成，后端启动每个任务时
可通过 set_varieties() 注入从数据库读取的启用品种，实现库外品种识别闭环。
"""

from __future__ import annotations

import base64
import importlib.util
import json
import re

import cv2
import numpy as np

from shared.constants import DEFAULT_FRUITS

from .config import EngineConfig
from .types import BBox, Detection

_UNKNOWN_NAME = "未知水果"


def _variety_index(items: list[dict] | None) -> tuple[list[str], dict[str, str]]:
    """把品种清单展平为 (中文名列表, 名称/编码/别名 -> 品种编码 映射)。

    元素结构：{"fruit_code": str, "fruit_name": str, "aliases": list[str]}
    """
    fruits = items or DEFAULT_FRUITS
    names: list[str] = []
    codes: dict[str, str] = {}
    for item in fruits:
        code = str(item["fruit_code"])
        name = str(item["fruit_name"])
        if name and name not in names:
            names.append(name)
        for key in (name, code, code.lower()):
            if key:
                codes.setdefault(key, code)
        for alias in item.get("aliases", []):
            alias = str(alias).strip()
            if alias:
                codes.setdefault(alias, code)
                codes.setdefault(alias.lower(), code)
    return names, codes


# 默认品种（从常量生成），供启动时 / 未注入品种库时兜底
_DEFAULT_NAMES, _DEFAULT_CODES = _variety_index(None)


def vlm_available(config: EngineConfig) -> bool:
    """密钥与 openai 依赖都就绪才算可用，避免无密钥时抛异常打断检测。"""
    if not (config.vlm_api_key or "").strip():
        return False
    try:
        return importlib.util.find_spec("openai") is not None
    except (ImportError, ValueError):
        return False


def _build_prompt(max_detections: int, fruit_names: list[str]) -> str:
    listing = "、".join(fruit_names)
    return (
        "你是水果品种识别专家。请识别图片中所有水果，只输出 JSON，不要输出任何解释文字。\n"
        f"系统已收录的品种（能对应上就优先用清单里的中文名）：{listing}\n"
        "若图中水果不在已收录清单内，fruit_name 直接给出你认为最准确的中文品种名"
        "（例如“香瓜”“人参果”），不要硬套成清单里的名字；确实看不出品种时填"
        f"“{_UNKNOWN_NAME}”。\n"
        "格式：\n"
        '{"fruits":[{"fruit_name":"人参果","fruit_en":"Pepino Melon",'
        '"category":"仁果类/柑橘类/浆果类/核果类/瓜果类/热带水果 六选一，不确定可留空",'
        '"bbox":[x1,y1,x2,y2],"confidence":0.0-1.0}]}\n'
        "要求：\n"
        "1. bbox 使用图片像素坐标，原点左上角；\n"
        f"2. 每张图最多 {max_detections} 个目标；\n"
        "3. 看不清或非水果不要输出。"
    )


class VLMDetector:
    name = "vlm"

    def __init__(self, config: EngineConfig) -> None:
        self.config = config
        if not config.vlm_api_key:
            raise RuntimeError("VLM 检测需要配置 DASHSCOPE_API_KEY")
        from openai import OpenAI  # 延迟导入

        self.client = OpenAI(
            api_key=config.vlm_api_key,
            base_url=config.vlm_base_url,
            timeout=config.vlm_timeout,
            max_retries=0,  # 超时不重试：kimi-k3 单次推理可达 100s，重试会把等待时间翻 3 倍
        )
        # 优先使用后端注入的库内品种，否则回退默认清单
        self._names, self._codes = _variety_index(config.fruit_varieties or None)
        if not self._names:
            self._names, self._codes = list(_DEFAULT_NAMES), dict(_DEFAULT_CODES)
        self.prompt = _build_prompt(config.max_detections, self._names)

    def set_varieties(self, items: list[dict] | None) -> None:
        """动态注入数据库启用品种清单并重建提示词；空清单时保留当前值。"""
        names, codes = _variety_index(items)
        if not names:
            return
        self._names = names
        self._codes = codes
        self.prompt = _build_prompt(self.config.max_detections, names)

    def detect(self, image: np.ndarray) -> list[Detection]:
        ok, buffer = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
        if not ok:
            return []
        b64 = base64.b64encode(buffer.tobytes()).decode("ascii")
        request: dict = dict(
            model=self.config.vlm_model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                        {"type": "text", "text": self.prompt},
                    ],
                }
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
        )
        try:
            response = self.client.chat.completions.create(**request)
        except Exception as exc:  # 部分模型（如 kimi-k3 系列）不接受 temperature，去掉后重试一次
            if "temperature" not in str(exc).lower():
                raise
            request.pop("temperature", None)
            response = self.client.chat.completions.create(**request)
        content = response.choices[0].message.content or "{}"
        payload = self._parse_json(content)
        h, w = image.shape[:2]
        detections: list[Detection] = []
        for item in payload.get("fruits", [])[: self.config.max_detections]:
            bbox = self._normalize_bbox(item.get("bbox"), w, h)
            if bbox is None:
                continue
            fruit_code = self._resolve_code(item)
            class_name = str(item.get("fruit_name") or item.get("fruit") or "").strip()
            if not class_name:
                class_name = fruit_code or _UNKNOWN_NAME
            try:
                confidence = float(item.get("confidence") or 0.75)
            except (TypeError, ValueError):
                confidence = 0.75
            # 库外品种不再丢弃：保留模型给出的中文名/英文名/类别，交由上层标记「未入库」
            proposed_en = None
            proposed_category = None
            if not fruit_code and class_name != _UNKNOWN_NAME:
                proposed_en = str(item.get("fruit_en") or "").strip() or None
                proposed_category = str(item.get("category") or "").strip() or None
            detections.append(
                Detection(
                    bbox=bbox,
                    class_name=class_name,
                    confidence=max(0.0, min(1.0, confidence)),
                    fruit_code=fruit_code,
                    proposed_en=proposed_en,
                    proposed_category=proposed_category,
                )
            )
        return detections

    def _resolve_code(self, item: dict) -> str | None:
        """兼容模型用中文名或英文编码/别名回答。"""
        for key in ("fruit_name", "fruit", "name"):
            raw = str(item.get(key) or "").strip()
            if not raw:
                continue
            code = self._codes.get(raw) or self._codes.get(raw.lower())
            if code:
                return code
        return None

    @staticmethod
    def _parse_json(text: str) -> dict:
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", text, re.S)
            if match:
                try:
                    return json.loads(match.group(0))
                except json.JSONDecodeError:
                    return {}
            return {}

    @staticmethod
    def _normalize_bbox(raw, width: int, height: int) -> BBox | None:
        if not raw or len(raw) != 4:
            return None
        try:
            values = [float(v) for v in raw]
        except (TypeError, ValueError):
            return None
        if max(values) <= 1.0:  # 归一化坐标
            values = [values[0] * width, values[1] * height, values[2] * width, values[3] * height]
        x1, y1, x2, y2 = (int(round(v)) for v in values)
        x1, x2 = max(0, min(x1, width)), max(0, min(x2, width))
        y1, y2 = max(0, min(y1, height)), max(0, min(y2, height))
        if x2 - x1 < 8 or y2 - y1 < 8:
            return None
        return BBox(x1, y1, x2, y2)