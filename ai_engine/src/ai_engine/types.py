"""AI 引擎内部数据结构。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class BBox:
    x1: int
    y1: int
    x2: int
    y2: int

    def as_list(self) -> list[int]:
        return [self.x1, self.y1, self.x2, self.y2]

    @property
    def width(self) -> int:
        return max(0, self.x2 - self.x1)

    @property
    def height(self) -> int:
        return max(0, self.y2 - self.y1)

    @property
    def area(self) -> int:
        return self.width * self.height

    @property
    def center(self) -> tuple[int, int]:
        return (self.x1 + self.width // 2, self.y1 + self.height // 2)


@dataclass
class Detection:
    bbox: BBox
    class_name: str
    confidence: float
    fruit_code: str | None = None
    proposed_en: str | None = None        # 未入库品种的英文名（大模型给出）
    proposed_category: str | None = None  # 未入库品种的类别猜测（大模型给出）


@dataclass
class FruitFeatures:
    color: str = "未知"
    dominant_hue: float = 0.0
    saturation_mean: float = 0.0
    value_mean: float = 0.0
    color_uniformity: float = 0.0   # 0-100
    roundness: float = 0.0          # 0-1
    aspect_ratio: float = 1.0
    area_px: int = 0
    equivalent_diameter_px: float = 0.0
    estimated_diameter_mm: float | None = None
    maturity: str = "未知"
    maturity_score: float = 60.0
    texture_entropy: float = 0.0
    ripeness_hue_ratio: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "color": self.color,
            "dominant_hue": round(self.dominant_hue, 2),
            "saturation_mean": round(self.saturation_mean, 2),
            "value_mean": round(self.value_mean, 2),
            "color_uniformity": round(self.color_uniformity, 2),
            "roundness": round(self.roundness, 3),
            "aspect_ratio": round(self.aspect_ratio, 3),
            "area_px": self.area_px,
            "equivalent_diameter_px": round(self.equivalent_diameter_px, 2),
            "estimated_diameter_mm": (
                round(self.estimated_diameter_mm, 2)
                if self.estimated_diameter_mm is not None
                else None
            ),
            "maturity": self.maturity,
            "maturity_score": round(self.maturity_score, 2),
            "texture_entropy": round(self.texture_entropy, 3),
            "ripeness_hue_ratio": self.ripeness_hue_ratio,
        }


@dataclass
class DefectInfo:
    defect_ratio: float = 0.0
    region_count: int = 0
    defect_score: float = 100.0
    defects: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "defect_ratio": round(self.defect_ratio, 4),
            "region_count": self.region_count,
            "defect_score": round(self.defect_score, 2),
            "defects": self.defects,
        }


@dataclass
class GradeResult:
    grade: str = "三级"
    score: float = 0.0
    appearance_score: float = 0.0
    size_score: float = 0.0
    maturity_score: float = 0.0
    defect_score: float = 0.0
    weights: dict = field(default_factory=dict)
    thresholds: list = field(default_factory=list)
    rule_name: str = "默认分级规则"
    rule_version: str = "v1"

    def to_dict(self) -> dict:
        return {
            "grade": self.grade,
            "score": round(self.score, 2),
            "detail": {
                "appearance_score": round(self.appearance_score, 2),
                "size_score": round(self.size_score, 2),
                "maturity_score": round(self.maturity_score, 2),
                "defect_score": round(self.defect_score, 2),
            },
            "weights": self.weights,
            "rule_name": self.rule_name,
            "rule_version": self.rule_version,
        }


@dataclass
class FruitResult:
    bbox: list[int]
    fruit_code: str | None
    fruit_name: str
    confidence: float
    features: FruitFeatures
    defect_info: DefectInfo
    grade_result: GradeResult
    # 品种库外的水果：保留大模型推测的名称，标记待入库（可一键采纳）
    unregistered: bool = False
    proposed_name: str | None = None
    proposed_en: str | None = None
    proposed_category: str | None = None

    def to_dict(self) -> dict:
        return {
            "bbox": self.bbox,
            "fruit_code": self.fruit_code,
            "fruit_name": self.fruit_name,
            "confidence": round(self.confidence, 4),
            "grade": self.grade_result.grade,
            "score": round(self.grade_result.score, 2),
            "features": self.features.to_dict(),
            "defect_info": self.defect_info.to_dict(),
            "defect_info_flat": {"defect_ratio": self.defect_info.defect_ratio},
            "grading": self.grade_result.to_dict(),
            "unregistered": self.unregistered,
            "proposed": (
                {"name": self.proposed_name, "en": self.proposed_en, "category": self.proposed_category}
                if self.unregistered
                else None
            ),
        }


@dataclass
class PipelineResult:
    fruits: list[FruitResult] = field(default_factory=list)
    backend: str = "opencv"
    detector_fallback: bool = False
    whole_image_fallback: bool = False  # 未检出目标、按整图兜底（多为非水果图片）
    image_width: int = 0
    image_height: int = 0
    elapsed_ms: float = 0.0
    annotated_jpeg: bytes | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "backend": self.backend,
            "detector_fallback": self.detector_fallback,
            "whole_image_fallback": self.whole_image_fallback,
            "image_size": {"width": self.image_width, "height": self.image_height},
            "elapsed_ms": round(self.elapsed_ms, 2),
            "count": len(self.fruits),
            "fruits": [f.to_dict() for f in self.fruits],
            "warnings": self.warnings,
        }