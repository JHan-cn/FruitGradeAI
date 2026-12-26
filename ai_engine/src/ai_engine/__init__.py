"""ai_engine：水果检测、特征提取、缺陷分析与分级规则引擎。

对外只需使用 `get_pipeline()` 或 `FruitGradingPipeline`。
"""

from ai_engine.config import EngineConfig  # noqa: F401
from ai_engine.defect_detector import DefectDetector  # noqa: F401
from ai_engine.detector import (  # noqa: F401
    COCO_FRUIT_MAP,
    OpenCVDetector,
    YoloDetector,
    build_detector,
)
from ai_engine.feature_extractor import FeatureExtractor  # noqa: F401
from ai_engine.grading_engine import (  # noqa: F401
    GradeRule,
    GradingEngine,
    evaluate_by_config,
)
from ai_engine.pipeline import FruitGradingPipeline, get_pipeline  # noqa: F401
from ai_engine.types import (  # noqa: F401
    BBox,
    DefectInfo,
    Detection,
    FruitFeatures,
    FruitResult,
    GradeResult,
    PipelineResult,
)

__version__ = "0.1.0"