"""表面缺陷检测：暗斑与褐变区域（传统视觉，零训练）。"""

from __future__ import annotations

import cv2
import numpy as np

from .types import BBox, DefectInfo


class DefectDetector:
    """在 ROI 内用自适应阈值 + HSV 约束定位暗斑/褐变，输出缺陷面积占比与区域数。

    说明：这是可解释的近似缺陷检测，用于规则引擎的缺陷评分；若后续训练了缺陷检测/
    分割模型，可替换本类实现，接口保持不变。
    """

    def __init__(self, dark_value_threshold: int = 125, edge_ignore_ratio: float = 0.06) -> None:
        self.dark_value_threshold = dark_value_threshold
        self.edge_ignore_ratio = edge_ignore_ratio

    def detect(self, image: np.ndarray, bbox: BBox) -> DefectInfo:
        h, w = image.shape[:2]
        x1, y1 = max(0, bbox.x1), max(0, bbox.y1)
        x2, y2 = min(w, bbox.x2), min(h, bbox.y2)
        roi = image[y1:y2, x1:x2]
        info = DefectInfo()
        if roi.size == 0:
            return info

        rh, rw = roi.shape[:2]
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        val = hsv[:, :, 2]

        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        adaptive = cv2.adaptiveThreshold(
            blurred, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 21, 12
        )
        dark_mask = ((val < self.dark_value_threshold).astype(np.uint8)) * 255
        mask = cv2.bitwise_and(adaptive, dark_mask)

        # 忽略 ROI 边缘（外接矩形角落的背景与阴影不算缺陷）
        margin = int(min(rh, rw) * self.edge_ignore_ratio)
        if margin > 0:
            mask[:margin, :] = 0
            mask[-margin:, :] = 0
            mask[:, :margin] = 0
            mask[:, -margin:] = 0

        kernel = np.ones((3, 3), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)

        defect_px = int(np.count_nonzero(mask))
        roi_area = float(rh * rw)
        info.defect_ratio = defect_px / roi_area if roi_area > 0 else 0.0

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        regions = []
        for contour in contours:
            area = float(cv2.contourArea(contour))
            if area < roi_area * 0.0005:  # 过滤噪点
                continue
            bx, by, bw, bh = cv2.boundingRect(contour)
            regions.append(
                {
                    "type": "暗斑/褐变",
                    "area_ratio": round(area / roi_area, 4),
                    "bbox": [bx + x1, by + y1, bw, bh],
                }
            )
        regions.sort(key=lambda r: r["area_ratio"], reverse=True)
        info.region_count = len(regions)
        info.defects = regions[:10]

        # 缺陷评分：无缺陷 100 分；缺陷占比 10% 约 62 分；25% 约 0 分
        info.defect_score = max(0.0, min(100.0, 100.0 - info.defect_ratio * 400.0))
        return info