"""FastAPI 应用入口。

启动：在项目根目录执行 `uv run --package backend uvicorn backend.main:app --reload`，
或直接运行 `python -m backend.main`。
"""

from __future__ import annotations

import mimetypes
import sys
import time
from pathlib import Path

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from loguru import logger
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware

from backend.api import api_router
from backend.config import settings
from backend.db import db_info, get_db, init_db
from backend.security import bearer_scheme, get_user_from_token
from backend.storage import get_storage
from shared.exceptions import BizError, NotFoundError, UnauthorizedError

# 日志
logger.remove()
logger.add(
    sys.stderr,
    level=settings.log_level,
    format="<green>{time:HH:mm:ss}</green> | <level>{level: <7}</level> | <cyan>{name}</cyan> - {message}",
)
Path(settings.log_dir).mkdir(parents=True, exist_ok=True)
logger.add(Path(settings.log_dir) / "app.log", rotation="10 MB", retention=5, encoding="utf-8")

app = FastAPI(
    title="水果智能分级分类系统 API",
    description="图片识别、分类、品质分级与检测任务管理（FastAPI + AI Engine）",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)


class TimingMiddleware(BaseHTTPMiddleware):
    """记录耗时并写入 operation_log（仅写操作，失败不影响主流程）。"""

    async def dispatch(self, request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        cost_ms = int((time.perf_counter() - started) * 1000)
        response.headers["X-Process-Time-Ms"] = str(cost_ms)
        if request.method in {"POST", "PUT", "DELETE", "PATCH"} and request.url.path.startswith(
            settings.api_prefix
        ):
            _write_operation_log(request, response.status_code, cost_ms)
        return response


def _write_operation_log(request: Request, status_code: int, cost_ms: int) -> None:
    try:
        from backend.db import SessionLocal
        from backend.models import OperationLog

        user_id = None
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            try:
                from backend.security import decode_token

                user_id = int(decode_token(auth[7:]).get("sub", 0)) or None
            except Exception:
                user_id = None
        with SessionLocal() as db:
            db.add(
                OperationLog(
                    user_id=user_id,
                    module=request.url.path.split("/")[3] if len(request.url.path.split("/")) > 3 else "",
                    action=request.method,
                    method=request.method,
                    path=request.url.path,
                    ip=request.client.host if request.client else None,
                    params={"query": dict(request.query_params)},
                    status_code=status_code,
                    cost_ms=cost_ms,
                )
            )
            db.commit()
    except Exception as exc:  # 审计失败不能影响业务
        logger.debug("写操作日志失败：{}", str(exc)[:120])


app.add_middleware(TimingMiddleware)

# 业务异常 -> 统一响应
@app.exception_handler(BizError)
async def biz_exception_handler(request: Request, exc: BizError):
    return JSONResponse(
        status_code=exc.http_status, content={"code": exc.code, "message": exc.message, "data": None}
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    # Pydantic v2 的 ctx 里可能带原始异常对象（如自定义校验器抛的 ValueError），直接 JSONResponse 会序列化失败；
    # 这里只保留可 JSON 化的字段，保证校验失败稳定返回 422。
    safe_errors = []
    for err in errors:
        item = {
            "type": err.get("type"),
            "loc": [str(part) for part in err.get("loc", [])],
            "msg": str(err.get("msg", "")),
            "input": err.get("input") if isinstance(err.get("input"), (str, int, float, bool, type(None))) else None,
        }
        safe_errors.append(item)
    first = safe_errors[0] if safe_errors else {}
    location = ".".join(first.get("loc", [])[1:])
    message = f"参数校验失败：{location} {first.get('msg', '')}".strip()
    return JSONResponse(status_code=422, content={"code": 422, "message": message, "data": safe_errors})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("未处理异常 {} {}", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"code": 500, "message": f"服务器内部错误：{type(exc).__name__}", "data": None},
    )


@app.on_event("startup")
def on_startup() -> None:
    logger.info("启动 {}（环境={}）", settings.app_name, settings.app_env)
    init_db()
    Path(settings.local_storage_dir).mkdir(parents=True, exist_ok=True)
    # 进程重启会把执行中的任务线程带走，这里把遗留的 PENDING/PROCESSING 任务重置并重新派发
    try:
        from backend.services.task_runner import start_recovered_tasks

        start_recovered_tasks()
    except Exception as exc:  # 恢复失败不能阻止服务启动
        logger.warning("启动恢复未完成任务失败：{}", str(exc)[:200])


app.include_router(api_router, prefix=settings.api_prefix)

# /health 的检测器信息缓存：build_detector 会加载 YOLO 权重，不能每次健康检查都重建
_detector_info_cache: dict | None = None


def _detector_info() -> dict:
    """返回缓存后的检测器信息；初始化失败不缓存，便于恢复后重新探测。"""
    global _detector_info_cache
    if _detector_info_cache is not None:
        return _detector_info_cache
    from ai_engine import EngineConfig, build_detector

    config = EngineConfig(
        detector_backend=settings.detector_backend,
        yolo_weights=settings.yolo_weights,
        yolo_conf=settings.yolo_conf,
        yolo_iou=settings.yolo_iou,
        yolo_device=settings.yolo_device,
        max_detections=settings.max_detections,
        vlm_enabled=settings.vlm_enabled,
        vlm_fallback=settings.vlm_fallback,
        vlm_fallback_min_conf=settings.vlm_fallback_min_conf,
        vlm_api_key=settings.dashscope_api_key,
        vlm_base_url=settings.dashscope_base_url,
        vlm_model=settings.vlm_model,
        vlm_timeout=settings.vlm_timeout,
    )
    try:
        detector, fallback, warnings = build_detector(config)
        info = {
            "backend": detector.name,
            "combo": getattr(detector, "combo_name", detector.name),
            "fallback": fallback,
            "warnings": warnings,
        }
    except Exception as exc:
        return {"backend": "unavailable", "error": str(exc)[:200]}
    _detector_info_cache = info
    return info


@app.get("/api/v1/health", tags=["系统"], summary="健康检查")
def health():
    return {
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
        "database": db_info(),
        "detector": _detector_info(),
        "storage": settings.storage_backend,
        "version": app.version,
    }


@app.get("/", tags=["系统"], include_in_schema=False)
def root():
    return {
        "app": settings.app_name,
        "message": "服务已启动",
        "docs": "/api/docs",
        "health": f"{settings.api_prefix}/health",
    }


# 前端构建产物（可选）：存在 frontend/dist 时由后端一并托管
_frontend_dist = Path(__file__).resolve().parents[3] / "frontend" / "dist"
if _frontend_dist.exists():
    app.mount("/app", StaticFiles(directory=str(_frontend_dist), html=True), name="frontend")

# 上传文件访问：不再裸挂静态目录，统一走鉴权下载。
# 浏览器 <img> 无法带 Authorization 请求头，这类场景用 ?token=<登录令牌> 传递。
Path(settings.local_storage_dir).mkdir(parents=True, exist_ok=True)


@app.get(f"{settings.static_url_prefix}/{{file_path:path}}", include_in_schema=False)
def serve_upload(
    file_path: str,
    token: str | None = Query(None, description="登录令牌（供 <img> 等无法带请求头的场景）"),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    raw_token = credentials.credentials if credentials and credentials.credentials else (token or "")
    if not raw_token:
        raise UnauthorizedError()
    get_user_from_token(raw_token, db)

    key = file_path.lstrip("/")
    storage = get_storage()
    if storage.name == "local":
        root = Path(settings.local_storage_dir).resolve()
        target = (root / key).resolve()
        # 防目录穿越：解析后的路径必须仍在存储根目录内
        if not target.is_relative_to(root) or not target.is_file():
            raise NotFoundError("文件不存在")
        return FileResponse(target)

    # MinIO/RustFS 等对象存储：由后端鉴权后代为读取，不再暴露桶内直链
    try:
        data = storage.read(key)
    except Exception as exc:
        raise NotFoundError("文件不存在") from exc
    media_type = mimetypes.guess_type(key)[0] or "application/octet-stream"
    return Response(content=data, media_type=media_type)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)