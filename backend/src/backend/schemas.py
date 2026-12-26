"""请求/响应 Pydantic 模型。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- 认证 ----------
class LoginRequest(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    password: str = Field(min_length=6, max_length=64)


class UserBrief(ORMModel):
    id: int
    username: str
    real_name: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserBrief
    roles: list[str] = []


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str = Field(min_length=6, max_length=64)


# ---------- 用户 ----------
class UserOut(ORMModel):
    id: int
    username: str
    real_name: str | None = None
    email: str | None = None
    phone: str | None = None
    status: int = 1
    last_login_at: datetime | None = None
    created_at: datetime | None = None


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    password: str = Field(min_length=6, max_length=64)
    real_name: str | None = None
    email: str | None = None
    phone: str | None = None
    role_codes: list[str] = Field(default_factory=lambda: ["OPERATOR"])


class UserUpdate(BaseModel):
    real_name: str | None = None
    email: str | None = None
    phone: str | None = None
    status: int | None = None
    role_codes: list[str] | None = None


# ---------- 品种 ----------
class FruitOut(ORMModel):
    id: int
    fruit_code: str
    fruit_name: str
    category_id: int | None = None
    category_name: str | None = None
    aliases: list = Field(default_factory=list)
    description: str | None = None
    status: int = 1
    created_at: datetime | None = None


class FruitCreate(BaseModel):
    fruit_code: str = Field(max_length=32)
    fruit_name: str = Field(max_length=50)
    category_id: int | None = None
    aliases: list[str] = Field(default_factory=list)
    description: str | None = None


class FruitUpdate(BaseModel):
    fruit_name: str | None = None
    category_id: int | None = None
    aliases: list[str] | None = None
    description: str | None = None
    status: int | None = None


class CategoryOut(ORMModel):
    id: int
    category_code: str
    category_name: str
    sort: int = 0


# ---------- 分级规则 ----------
class RuleOut(ORMModel):
    id: int
    fruit_id: int
    fruit_code: str | None = None
    fruit_name: str | None = None
    rule_name: str
    version: str
    weights: dict = Field(default_factory=dict)
    thresholds: list = Field(default_factory=list)
    size_range: dict = Field(default_factory=dict)
    is_default: int = 0
    status: int = 1
    created_at: datetime | None = None


class RuleUpsert(BaseModel):
    fruit_id: int
    rule_name: str = "默认分级规则"
    version: str = "v1"
    weights: dict = Field(
        default_factory=lambda: {"appearance": 0.30, "size": 0.25, "maturity": 0.25, "defect": 0.20}
    )
    thresholds: list = Field(
        default_factory=lambda: [
            {"grade": "特级", "min_score": 90},
            {"grade": "一级", "min_score": 80},
            {"grade": "二级", "min_score": 70},
            {"grade": "三级", "min_score": 0},
        ]
    )
    size_range: dict = Field(default_factory=lambda: {"min": 65, "max": 95})
    is_default: int = 1


class RuleEvaluateRequest(BaseModel):
    """手动传入特征做规则试算，便于调阈值。"""

    rule_id: int | None = None
    color_uniformity: float = 80
    roundness: float = 0.9
    aspect_ratio: float = 1.0
    area_px: int = 40000
    image_area_px: int = 640 * 480
    estimated_diameter_mm: float | None = None
    maturity_score: float = 90
    defect_ratio: float = 0.02


# ---------- 图片 ----------
class ImageOut(ORMModel):
    id: int
    image_no: str
    original_name: str
    url: str | None = None
    file_size: int = 0
    mime_type: str
    width: int | None = None
    height: int | None = None
    source: str = "upload"
    upload_user_id: int | None = None
    created_at: datetime | None = None


class ImageUploadResult(BaseModel):
    image: ImageOut
    duplicate: bool = False
    task: "TaskOut | None" = None


# ---------- 检测 ----------
class DetectionCreateRequest(BaseModel):
    image_id: int
    fruit_id: int | None = None
    rule_id: int | None = None
    detector: str | None = None  # auto / yolo / vlm / opencv，留空按 auto


class TaskOut(ORMModel):
    id: int
    task_no: str
    task_type: str = "fruit_grading"
    image_id: int
    fruit_id: int | None = None
    rule_id: int | None = None
    detector: str = "auto"
    status: str
    progress: int = 0
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime | None = None
    image_url: str | None = None
    annotated_image_url: str | None = None
    result_count: int = 0
    fruit_names: list[str] = Field(default_factory=list)
    top_grade: str | None = None
    elapsed_ms: float | None = None


class ResultOut(ORMModel):
    id: int
    task_id: int
    fruit_index: int
    bbox: list = Field(default_factory=list)
    fruit_code: str | None = None
    fruit_name: str | None = None
    confidence: float | None = None
    grade: str | None = None
    score: float | None = None
    features: dict = Field(default_factory=dict)
    defect_info: dict = Field(default_factory=dict)
    grading_detail: dict = Field(default_factory=dict)
    annotated_image_url: str | None = None
    created_at: datetime | None = None


class TaskDetailOut(TaskOut):
    results: list[ResultOut] = Field(default_factory=list)
    backend: str | None = None
    detector_fallback: bool = False
    warnings: list[str] = Field(default_factory=list)


class QuickDetectResponse(BaseModel):
    task: TaskOut
    results: list[ResultOut] = Field(default_factory=list)


# ---------- 模型管理 ----------
class ModelOut(ORMModel):
    id: int
    model_name: str
    model_type: str
    framework: str
    version: str
    file_path: str | None = None
    backend: str | None = None
    metrics: dict = Field(default_factory=dict)
    is_active: int = 0
    status: int = 1
    description: str | None = None
    created_at: datetime | None = None


class ModelUpsert(BaseModel):
    model_name: str = Field(max_length=64)
    model_type: Literal["detection", "classification", "defect", "vlm"] = "detection"
    framework: str = "pytorch"
    version: str = "v1"
    file_path: str | None = None
    backend: str | None = None
    metrics: dict = Field(default_factory=dict)
    description: str | None = None


# ---------- 统计 ----------
class OverviewStats(BaseModel):
    total_images: int = 0
    total_tasks: int = 0
    success_tasks: int = 0
    failed_tasks: int = 0
    avg_score: float = 0.0
    grade_distribution: dict[str, int] = Field(default_factory=dict)
    fruit_distribution: dict[str, int] = Field(default_factory=dict)
    daily_trend: list[dict] = Field(default_factory=list)
    avg_cost_ms: float = 0.0
    today_tasks: int = 0


class HealthOut(BaseModel):
    status: str
    app: str
    env: str
    database: dict
    detector: dict
    storage: str
    version: str