"""外观特征提取：颜色、圆度、纹理、尺寸与成熟度（OpenCV）。"""

from __future__ import annotations

import math

import cv2
import numpy as np

from .types import BBox, FruitFeatures

_COLOR_NAMES = [
    (10, "红色"),
    (22, "橙色"),
    (35, "黄色"),
    (85, "绿色"),
    (130, "蓝色"),
    (160, "紫色"),
]


def _color_name(hue: float) -> str:
    if hue < 10 or hue >= 160:
        return "红色"
    for limit, name in _COLOR_NAMES:
        if hue < limit:
            return name
    return "混合色"


def _texture_entropy(gray: np.ndarray) -> float:
    """灰度直方图香农熵（归一化到 0-1）。"""
    hist = cv2.calcHist([gray], [0], None, [256], [0, 256]).ravel()
    total = float(hist.sum())
    if total <= 0:
        return 0.0
    prob = hist[hist > 0] / total
    entropy = float(-(prob * np.log2(prob)).sum())
    return min(1.0, entropy / 8.0)


class FeatureExtractor:
    """在 ROI 内计算分级所需的结构化外观特征。"""

    def __init__(self, px_per_mm: float | None = None) -> None:
        self.px_per_mm = px_per_mm

    def extract(self, image: np.ndarray, bbox: BBox) -> FruitFeatures:
        h, w = image.shape[:2]
        x1, y1 = max(0, bbox.x1), max(0, bbox.y1)
        x2, y2 = min(w, bbox.x2), min(h, bbox.y2)
        roi = image[y1:y2, x1:x2]
        features = FruitFeatures()
        if roi.size == 0:
            return features

        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        hue_ch, sat_ch, val_ch = cv2.split(hsv)

        # 仅统计前景像素（去除外接矩形内的背景角落）
        fg_mask = ((sat_ch > 45) & (val_ch > 30)).astype(np.uint8)
        fg_count = int(fg_mask.sum())
        if fg_count < 30:
            fg_mask = np.ones_like(fg_mask)
            fg_count = int(fg_mask.sum())

        sat_vals = sat_ch[fg_mask.astype(bool)]
        val_vals = val_ch[fg_mask.astype(bool)]
        hue_vals = hue_ch[fg_mask.astype(bool)]

        features.saturation_mean = float(np.mean(sat_vals))
        features.value_mean = float(np.mean(val_vals))
        features.dominant_hue = float(np.median(hue_vals))
        features.color = _color_name(features.dominant_hue)

        # 颜色均匀度：饱和度与明度的离散程度越小，外观越均匀
        sat_std = float(np.std(sat_vals))
        val_std = float(np.std(val_vals))
        uniformity = 100.0 - (sat_std * 0.75 + val_std * 0.45)
        features.color_uniformity = max(0.0, min(100.0, uniformity))

        # 几何：用前景轮廓计算圆度与长宽比
        contours, _ = cv2.findContours(fg_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if contours:
            contour = max(contours, key=cv2.contourArea)
            area = float(cv2.contourArea(contour))
            perimeter = float(cv2.arcLength(contour, True))
            feature_bbox = cv2.boundingRect(contour)
            bw, bh = feature_bbox[2], feature_bbox[3]
            features.area_px = int(area)
            if perimeter > 0:
                features.roundness = max(0.0, min(1.0, 4.0 * math.pi * area / (perimeter**2)))
            if bh > 0:
                features.aspect_ratio = round(bw / bh, 3)
            if area > 0:
                features.equivalent_diameter_px = 2.0 * math.sqrt(area / math.pi)
                if self.px_per_mm:
                    features.estimated_diameter_mm = features.equivalent_diameter_px / self.px_per_mm

        if features.area_px == 0:
            features.area_px = bbox.area
            features.equivalent_diameter_px = math.sqrt(bbox.area / math.pi) * 1.128

        # 成熟度：按色相分布判断（红/橙=成熟，绿=未熟，暗紫=过熟）
        total = max(1, hue_vals.size)
        green = float(np.count_nonzero((hue_vals >= 35) & (hue_vals < 85)) / total)
        red = float(np.count_nonzero((hue_vals < 12) | (hue_vals >= 160)) / total)
        orange_yellow = float(
            np.count_nonzero(((hue_vals >= 12) & (hue_vals < 35))) / total
        )
        dark = float(np.count_nonzero(val_vals < 60) / total)
        features.ripeness_hue_ratio = {
            "green": round(green, 3),
            "red": round(red, 3),
            "orange_yellow": round(orange_yellow, 3),
            "dark": round(dark, 3),
        }

        if green > 0.35:
            features.maturity = "未熟"
            features.maturity_score = max(40.0, 95.0 - green * 80.0)
        elif dark > 0.35:
            features.maturity = "过熟"
            features.maturity_score = 65.0
        else:
            features.maturity = "成熟"
            features.maturity_score = min(100.0, 88.0 + red * 10.0)

        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        features.texture_entropy = _texture_entropy(gray)
        return features