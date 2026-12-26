"""分级规则引擎：加权评分 + 可配置阈值（对应文档 4.4）。

S = W1*S1 + W2*S2 + W3*S3 + W4*S4
S1 外观、S2 尺寸、S3 成熟度、S4 缺陷；默认权重 0.30/0.25/0.25/0.20。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from shared.constants import DEFAULT_GRADE_THRESHOLDS, DEFAULT_GRADING_WEIGHTS

from .types import DefectInfo, FruitFeatures, GradeResult

DEFAULT_SIZE_RANGE_MM = {"min": 65.0, "max": 95.0}


@dataclass
class GradeRule:
    name: str = "默认分级规则"
    version: str = "v1"
    fruit_code: str = "APPLE"
    weights: dict = field(default_factory=lambda: dict(DEFAULT_GRADING_WEIGHTS))
    thresholds: list = field(default_factory=lambda: [dict(t) for t in DEFAULT_GRADE_THRESHOLDS])
    size_range_mm: dict = field(default_factory=lambda: dict(DEFAULT_SIZE_RANGE_MM))
    ideal_area_ratio: dict = field(default_factory=lambda: {"min": 0.03, "max": 0.22})

    @classmethod
    def from_config(cls, config: dict) -> "GradeRule":
        """由数据库中的 rule_config(JSON) 构建规则，缺省字段用默认值。"""
        if not config:
            return cls()
        return cls(
            name=config.get("name", cls.name),
            version=config.get("version", cls.version),
            fruit_code=config.get("fruit_code", cls.fruit_code),
            weights={**DEFAULT_GRADING_WEIGHTS, **(config.get("weights") or {})},
            thresholds=config.get("thresholds") or [dict(t) for t in DEFAULT_GRADE_THRESHOLDS],
            size_range_mm={**DEFAULT_SIZE_RANGE_MM, **(config.get("size_range_mm") or {})},
            ideal_area_ratio={
                "min": 0.03,
                "max": 0.22,
                **(config.get("ideal_area_ratio") or {}),
            },
        )


class GradingEngine:
    def evaluate(
        self,
        features: FruitFeatures,
        defect: DefectInfo,
        rule: GradeRule | None = None,
        image_area_px: int | None = None,
    ) -> GradeResult:
        rule = rule or GradeRule()

        # S1 外观：颜色均匀度 60% + 形状规则度 40%
        shape_score = max(0.0, min(100.0, features.roundness * 100.0))
        aspect_penalty = min(20.0, abs(features.aspect_ratio - 1.0) * 60.0)
        appearance = features.color_uniformity * 0.6 + shape_score * 0.4 - aspect_penalty
        appearance = max(0.0, min(100.0, appearance))

        # S2 尺寸：有标定按毫米，否则按目标区域内面积占比
        size_score = 70.0
        if features.estimated_diameter_mm is not None:
            target_min = rule.size_range_mm.get("min", 65.0)
            target_max = rule.size_range_mm.get("max", 95.0)
            d = features.estimated_diameter_mm
            if target_min <= d <= target_max:
                size_score = 100.0
            elif d < target_min:
                size_score = max(40.0, 100.0 - (target_min - d) / target_min * 120.0)
            else:
                size_score = max(50.0, 100.0 - (d - target_max) / target_max * 100.0)
        elif image_area_px:
            ratio = features.area_px / float(image_area_px)
            low = rule.ideal_area_ratio.get("min", 0.03)
            high = rule.ideal_area_ratio.get("max", 0.22)
            if ratio < low:
                size_score = max(55.0, 70.0 + (ratio / low) * 20.0)
            elif ratio > high:
                size_score = max(60.0, 100.0 - (ratio - high) * 120.0)
            else:
                size_score = min(100.0, 92.0 + (ratio - low) / max(1e-6, high - low) * 8.0)

        # S3 成熟度、S4 缺陷
        maturity_score = max(0.0, min(100.0, features.maturity_score))
        defect_score = max(0.0, min(100.0, defect.defect_score))

        weights = rule.weights
        total = (
            appearance * weights.get("appearance", 0.30)
            + size_score * weights.get("size", 0.25)
            + maturity_score * weights.get("maturity", 0.25)
            + defect_score * weights.get("defect", 0.20)
        )
        total = round(max(0.0, min(100.0, total)), 2)

        grade = "三级"
        for threshold in sorted(rule.thresholds, key=lambda t: t.get("min_score", 0), reverse=True):
            if total >= float(threshold.get("min_score", 0)):
                grade = str(threshold.get("grade", "三级"))
                break

        return GradeResult(
            grade=grade,
            score=total,
            appearance_score=appearance,
            size_score=size_score,
            maturity_score=maturity_score,
            defect_score=defect_score,
            weights=dict(weights),
            thresholds=list(rule.thresholds),
            rule_name=rule.name,
            rule_version=rule.version,
        )


def evaluate_by_config(
    features: FruitFeatures,
    defect: DefectInfo,
    rule_config: dict | None,
    image_area_px: int | None = None,
) -> GradeResult:
    """供后端直接调用的便捷函数：从 JSONB 规则配置打分。"""
    return GradingEngine().evaluate(
        features, defect, GradeRule.from_config(rule_config or {}), image_area_px
    )