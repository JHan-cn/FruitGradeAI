"""模型训练脚本：YOLO 目标检测微调 + ResNet18 品种分类微调。

用法：
    # 1) 目标检测（YOLO 格式数据集，data.yaml 中 nc/names/train/val 齐全）
    uv run --extra yolo python scripts/train.py detect --data datasets/apple/data.yaml \
        --model yolo11n.pt --epochs 50 --imgsz 640

    # 2) 品种分类（ImageFolder 结构：datasets/fruit_cls/train/<品种>/xxx.jpg）
    uv run --extra yolo python scripts/train.py classify --data datasets/fruit_cls \
        --epochs 20 --batch 16

产物：
    runs/detect/train*/weights/best.pt          （检测权重，复制到 model_weights/ 使用）
    model_weights/fruit_cls.pt + .labels.json   （分类权重，ai_engine 自动加载）
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def train_detect(args: argparse.Namespace) -> None:
    from ultralytics import YOLO

    model = YOLO(args.model)
    model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project=str(ROOT / "runs" / "detect"),
        name=args.name,
        exist_ok=True,
    )
    best = ROOT / "runs" / "detect" / args.name / "weights" / "best.pt"
    print(f"\n训练完成：{best}")
    print(f"复制使用：cp {best} model_weights/yolo11n.pt（或改 .env 的 YOLO_WEIGHTS）")


def train_classify(args: argparse.Namespace) -> None:
    import torch
    from torch import nn
    from torch.utils.data import DataLoader
    from torchvision import datasets, models, transforms

    data_root = Path(args.data)
    train_dir = data_root / "train"
    val_dir = data_root / "val"
    if not train_dir.exists():
        raise SystemExit(f"目录不存在：{train_dir}（需 ImageFolder 结构）")

    transform_train = transforms.Compose(
        [
            transforms.RandomResizedCrop(224, scale=(0.7, 1.0)),
            transforms.RandomHorizontalFlip(),
            transforms.ColorJitter(0.2, 0.2, 0.2),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ]
    )
    transform_val = transforms.Compose(
        [
            transforms.Resize(256),
            transforms.CenterCrop(224),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ]
    )

    train_ds = datasets.ImageFolder(str(train_dir), transform=transform_train)
    val_ds = datasets.ImageFolder(str(val_dir), transform=transform_val) if val_dir.exists() else None
    print(f"类别：{train_ds.classes}，训练样本：{len(train_ds)}")

    device = torch.device(args.device if args.device != "auto" else ("cuda" if torch.cuda.is_available() else "cpu"))
    model = models.resnet18(weights=models.ResNet18_Weights.IMAGENET1K_V1)
    model.fc = nn.Linear(model.fc.in_features, len(train_ds.classes))
    model.to(device)

    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
    train_loader = DataLoader(train_ds, batch_size=args.batch, shuffle=True, num_workers=0)

    model.train()
    for epoch in range(args.epochs):
        total, correct, loss_sum = 0, 0, 0.0
        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad()
            outputs = model(images)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer.step()
            loss_sum += loss.item() * labels.size(0)
            correct += (outputs.argmax(1) == labels).sum().item()
            total += labels.size(0)
        print(f"epoch {epoch + 1}/{args.epochs} loss={loss_sum / max(1, total):.4f} acc={correct / max(1, total):.4f}")

    if val_ds is not None:
        model.eval()
        val_loader = DataLoader(val_ds, batch_size=args.batch, num_workers=0)
        correct, total = 0, 0
        with torch.no_grad():
            for images, labels in val_loader:
                images, labels = images.to(device), labels.to(device)
                correct += (model(images).argmax(1) == labels).sum().item()
                total += labels.size(0)
        print(f"验证集准确率：{correct / max(1, total):.4f}")

    out_dir = ROOT / "model_weights"
    out_dir.mkdir(parents=True, exist_ok=True)
    weight_path = out_dir / "fruit_cls.pt"
    torch.save(model.state_dict(), weight_path)
    (out_dir / "fruit_cls.labels.json").write_text(
        json.dumps(train_ds.classes, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n已保存：{weight_path}")
    print(f"类别文件：{out_dir / 'fruit_cls.labels.json'}")
    print("说明：labels 顺序需与水果编码一致（如 [\"APPLE\",\"ORANGE\",\"BANANA\"]），否则请手动调整。")


def main() -> None:
    parser = argparse.ArgumentParser(description="水果分级模型训练")
    sub = parser.add_subparsers(dest="task", required=True)

    detect = sub.add_parser("detect", help="YOLO 目标检测微调")
    detect.add_argument("--data", required=True, help="data.yaml 路径")
    detect.add_argument("--model", default="yolo11n.pt")
    detect.add_argument("--epochs", type=int, default=50)
    detect.add_argument("--imgsz", type=int, default=640)
    detect.add_argument("--batch", type=int, default=16)
    detect.add_argument("--device", default="auto")
    detect.add_argument("--name", default="fruit_detect")
    detect.set_defaults(func=train_detect)

    classify = sub.add_parser("classify", help="ResNet18 品种分类微调")
    classify.add_argument("--data", required=True, help="ImageFolder 根目录（含 train/val）")
    classify.add_argument("--epochs", type=int, default=20)
    classify.add_argument("--batch", type=int, default=16)
    classify.add_argument("--lr", type=float, default=3e-4)
    classify.add_argument("--device", default="auto")
    classify.set_defaults(func=train_classify)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()