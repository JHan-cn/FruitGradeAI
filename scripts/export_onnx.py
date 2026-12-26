"""导出 ONNX 模型（部署到 CPU/ONNX Runtime 场景）。

用法：
    uv run --extra yolo python scripts/export_onnx.py model_weights/best.pt
    uv run --extra yolo python scripts/export_onnx.py model_weights/fruit_cls.pt --kind classify
"""

from __future__ import annotations

import argparse
from pathlib import Path


def export_detect(weights: Path, imgsz: int) -> Path:
    from ultralytics import YOLO

    model = YOLO(str(weights))
    output = model.export(format="onnx", imgsz=imgsz, dynamic=False, simplify=True)
    print(f"ONNX 已导出：{output}")
    return Path(output)


def export_classify(weights: Path, labels: Path | None) -> None:
    """导出 ResNet18 分类模型为 ONNX（自动读取同目录 labels.json 推断类别数）。"""
    import json

    import torch
    from torchvision import models

    labels_file = labels or weights.with_suffix(".labels.json")
    if not labels_file.exists():
        raise SystemExit(f"缺少类别文件：{labels_file}")
    classes = json.loads(labels_file.read_text(encoding="utf-8"))

    model = models.resnet18(weights=None)
    model.fc = torch.nn.Linear(model.fc.in_features, len(classes))
    model.load_state_dict(torch.load(weights, map_location="cpu"))
    model.eval()

    dummy = torch.randn(1, 3, 224, 224)
    output = weights.with_suffix(".onnx")
    torch.onnx.export(
        model,
        dummy,
        str(output),
        input_names=["input"],
        output_names=["logits"],
        opset_version=17,
        dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
    )
    print(f"ONNX 已导出：{output}（类别 {len(classes)} 个）")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("weights", help=".pt 权重路径")
    parser.add_argument("--kind", choices=["detect", "classify"], default="detect")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--labels", help="分类标签 json 路径（默认与权重同名）")
    args = parser.parse_args()

    weights = Path(args.weights)
    if not weights.exists():
        raise SystemExit(f"权重不存在：{weights}")
    if args.kind == "detect":
        export_detect(weights, args.imgsz)
    else:
        export_classify(weights, Path(args.labels) if args.labels else None)


if __name__ == "__main__":
    main()