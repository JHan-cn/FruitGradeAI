"""共享枚举：任务状态、等级、角色、任务类型、模型类型。"""

from enum import StrEnum


class TaskStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class GradeLevel(StrEnum):
    PREMIUM = "特级"
    FIRST = "一级"
    SECOND = "二级"
    THIRD = "三级"


class RoleCode(StrEnum):
    SUPER_ADMIN = "SUPER_ADMIN"
    ADMIN = "ADMIN"
    OPERATOR = "OPERATOR"
    ANALYST = "ANALYST"


class TaskType(StrEnum):
    FRUIT_GRADING = "fruit_grading"
    BATCH_GRADING = "batch_grading"


class ModelType(StrEnum):
    DETECTION = "detection"
    CLASSIFICATION = "classification"
    DEFECT = "defect"
    VLM = "vlm"


class DetectorBackend(StrEnum):
    YOLO = "yolo"
    OPENCV = "opencv"
    VLM = "vlm"