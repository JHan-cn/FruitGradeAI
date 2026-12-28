"""ORM 模型：与 sql/schema.sql 的 13 张表一一对应。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.db import Base

# PostgreSQL 用 JSONB，SQLite 退化为 JSON（TEXT）
JSONType = JSON().with_variant(JSONB(), "postgresql")

# PostgreSQL 用 BIGSERIAL；SQLite 只有 INTEGER PRIMARY KEY 才会自增，故做类型变体
PK_TYPE = BigInteger().with_variant(Integer, "sqlite")


class User(Base):
    __tablename__ = "sys_user"

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(100), nullable=False)
    real_name: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    # 1 = 下次使用前必须先修改密码（首次登录或管理员重置密码后置位）
    must_change_password: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Role(Base):
    __tablename__ = "sys_role"

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    role_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    role_name: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Permission(Base):
    __tablename__ = "sys_permission"

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    perm_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    perm_name: Mapped[str] = mapped_column(String(50), nullable=False)
    perm_type: Mapped[str] = mapped_column(String(16), nullable=False, default="api")
    parent_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_permission.id", ondelete="SET NULL"))
    path: Mapped[str | None] = mapped_column(String(128))
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (CheckConstraint("perm_type IN ('menu','api')", name="ck_sys_permission_type"),)


class UserRole(Base):
    __tablename__ = "sys_user_role"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sys_user.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("sys_role.id", ondelete="CASCADE"), primary_key=True
    )


class FruitCategory(Base):
    __tablename__ = "fruit_category"

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    category_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    category_name: Mapped[str] = mapped_column(String(50), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FruitInfo(Base):
    __tablename__ = "fruit_info"

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    fruit_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    fruit_name: Mapped[str] = mapped_column(String(50), nullable=False)
    category_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("fruit_category.id", ondelete="SET NULL")
    )
    aliases: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    description: Mapped[str | None] = mapped_column(String(500))
    sample_image_url: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class FruitGradeRule(Base):
    __tablename__ = "fruit_grade_rule"

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    fruit_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("fruit_info.id", ondelete="CASCADE"), nullable=False
    )
    rule_name: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[str] = mapped_column(String(16), nullable=False, default="v1")
    weights: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    thresholds: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    size_range: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    is_default: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (UniqueConstraint("fruit_id", "version", name="uq_fruit_grade_rule_version"),)


class ImageRecord(Base):
    __tablename__ = "image_record"

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    image_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(16), nullable=False, default="local")
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str | None] = mapped_column(Text)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    mime_type: Mapped[str] = mapped_column(String(50), nullable=False)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    md5: Mapped[str | None] = mapped_column(CHAR(32))
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="upload")
    upload_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sys_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DetectionTask(Base):
    __tablename__ = "detection_task"

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    task_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    task_type: Mapped[str] = mapped_column(String(32), nullable=False, default="fruit_grading")
    image_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("image_record.id", ondelete="CASCADE"), nullable=False
    )
    fruit_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("fruit_info.id", ondelete="SET NULL"))
    rule_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("fruit_grade_rule.id", ondelete="SET NULL")
    )
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id", ondelete="SET NULL"))
    detector: Mapped[str] = mapped_column(String(16), nullable=False, default="auto")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    progress: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    priority: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=5)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','PROCESSING','SUCCESS','FAILED','CANCELLED')",
            name="ck_detection_task_status",
        ),
        Index("idx_detection_task_status", "status", "created_at"),
    )


class DetectionResult(Base):
    __tablename__ = "detection_result"

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    task_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("detection_task.id", ondelete="CASCADE"), nullable=False
    )
    fruit_index: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    bbox: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    fruit_code: Mapped[str | None] = mapped_column(String(32))
    fruit_name: Mapped[str | None] = mapped_column(String(50))
    confidence: Mapped[float | None] = mapped_column(Numeric(5, 4))
    grade: Mapped[str | None] = mapped_column(String(8))
    score: Mapped[float | None] = mapped_column(Numeric(5, 2))
    features: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    defect_info: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    grading_detail: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    model_id: Mapped[int | None] = mapped_column(BigInteger)
    rule_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("fruit_grade_rule.id", ondelete="SET NULL")
    )
    annotated_image_url: Mapped[str | None] = mapped_column(String(500))
    # ---- 人工复核字段：保留机器原始结果，复核值单独记录，便于对比与纠错率统计 ----
    reviewed_grade: Mapped[str | None] = mapped_column(String(8))
    reviewed_fruit_name: Mapped[str | None] = mapped_column(String(50))
    reviewed_fruit_code: Mapped[str | None] = mapped_column(String(32))
    review_reason: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[int | None] = mapped_column(BigInteger)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AiModel(Base):
    __tablename__ = "ai_model"

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_type: Mapped[str] = mapped_column(String(20), nullable=False, default="detection")
    framework: Mapped[str] = mapped_column(String(32), nullable=False, default="pytorch")
    version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    file_path: Mapped[str | None] = mapped_column(String(255))
    backend: Mapped[str | None] = mapped_column(String(32))
    metrics: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    is_active: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    status: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    description: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "model_type IN ('detection','classification','defect','vlm')", name="ck_ai_model_type"
        ),
    )


class ModelInferenceLog(Base):
    __tablename__ = "model_inference_log"

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    model_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ai_model.id", ondelete="SET NULL"))
    task_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("detection_task.id", ondelete="CASCADE")
    )
    input_ref: Mapped[str | None] = mapped_column(String(255))
    output_summary: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    cost_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    success: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OperationLog(Base):
    __tablename__ = "operation_log"

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("sys_user.id", ondelete="SET NULL"))
    module: Mapped[str | None] = mapped_column(String(32))
    action: Mapped[str | None] = mapped_column(String(64))
    method: Mapped[str | None] = mapped_column(String(8))
    path: Mapped[str | None] = mapped_column(String(255))
    ip: Mapped[str | None] = mapped_column(String(64))
    params: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    status_code: Mapped[int | None] = mapped_column(Integer)
    cost_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())