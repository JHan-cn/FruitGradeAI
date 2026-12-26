"""品种分类器（可选 CNN）。

默认使用目标检测给出的类别（COCO 预训练可直接区分 apple/orange/banana）。
若项目中训练了专门的品种分类权重（model_weights/fruit_cls.pt，格式由 scripts/train.py 产出），
则自动加载 ResNet18 迁移学习模型做细分品种识别。
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

import cv2
import numpy as np

from .types import BBox


class SpeciesClassifier:
    def __init__(self, weights_path: str = "./model_weights/fruit_cls.pt", device: str = "auto") -> None:
        self.weights_path = weights_path
        self.device = device
        self.available = False
        self.labels: list[str] = []
        self._model = None

    def _try_load(self) -> None:
        if self.available:
            return
        if importlib.util.find_spec("torch") is None:
            return
        if not os.path.exists(self.weights_path):
            return
        try:
            import torch
            from torchvision import models

            labels_file = Path(self.weights_path).with_suffix(".labels.json")
            if labels_file.exists():
                self.labels = json.loads(labels_file.read_text(encoding="utf-8"))
            if not self.labels:
                return
            model = models.resnet18(weights=None)
            model.fc = torch.nn.Linear(model.fc.in_features, len(self.labels))
            state = torch.load(self.weights_path, map_location="cpu")
            model.load_state_dict(state)
            model.eval()
            self._model = model
            self.available = True
        except Exception:
            self.available = False

    def classify(self, image: np.ndarray, bbox: BBox) -> tuple[str, float] | None:
        """返回 (fruit_code, confidence)；不可用时返回 None。"""
        self._try_load()
        if not self.available or self._model is None:
            return None
        import torch
        from torchvision import transforms

        h, w = image.shape[:2]
        roi = image[max(0, bbox.y1): min(h, bbox.y2), max(0, bbox.x1): min(w, bbox.x2)]
        if roi.size == 0:
            return None
        rgb = cv2.cvtColor(roi, cv2.COLOR_BGR2RGB)
        transform = transforms.Compose(
            [
                transforms.ToPILImage(),
                transforms.Resize((224, 224)),
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
            ]
        )
        with torch.no_grad():
            tensor = transform(rgb).unsqueeze(0)
            logits = self._model(tensor)
            prob = torch.softmax(logits, dim=1)[0]
            idx = int(torch.argmax(prob).item())
        return self.labels[idx], float(prob[idx].item())