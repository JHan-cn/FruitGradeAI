"""应用配置：全部来自环境变量 / .env，字段名大小写不敏感。"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # 基础
    app_name: str = "FruitGradeAI"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "dev-secret-key-change-me-in-production-0123456789"
    access_token_expire_minutes: int = 720
    api_prefix: str = "/api/v1"

    # 数据库：默认 PostgreSQL；连不上且允许时回退 SQLite，保证本地可直接启动
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/fruit_grade"
    allow_sqlite_fallback: bool = True
    sqlite_fallback_url: str = "sqlite:///./data/fruitgrade.db"
    db_echo: bool = False

    # 存储
    storage_backend: str = "local"
    local_storage_dir: str = "./data/uploads"
    static_url_prefix: str = "/static/uploads"
    public_base_url: str = "http://localhost:8000"
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "fruit-images"
    minio_secure: bool = False

    # 队列
    celery_enabled: bool = False
    # 进程内推理并发上限：超出的任务在信号量上排队，排队期间状态保持 PENDING
    max_concurrent_tasks: int = 2
    redis_url: str = "redis://localhost:6379/0"

    # AI 引擎
    detector_backend: str = "auto"
    yolo_weights: str = "./model_weights/yolo11n.pt"
    yolo_conf: float = 0.35
    yolo_iou: float = 0.45
    yolo_device: str = "auto"
    max_detections: int = 20
    px_per_mm: float = 0.0
    fallback_whole_image: bool = True

    # 百炼 VLM
    vlm_enabled: bool = False
    vlm_fallback: bool = True
    vlm_fallback_min_conf: float = 0.75
    dashscope_api_key: str = ""
    dashscope_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    vlm_model: str = "qwen3-vl-plus"
    vlm_timeout: int = 30

    # CORS / 日志
    cors_origins: str = "*"
    log_dir: str = "./logs"
    log_level: str = "INFO"

    @property
    def cors_origin_list(self) -> list[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()