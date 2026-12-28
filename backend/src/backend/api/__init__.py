"""API 路由汇总。"""

from fastapi import APIRouter

from backend.api import (
    auth,
    detection,
    export,
    fruits,
    grading,
    images,
    logs,
    models,
    statistics,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(fruits.router)
api_router.include_router(images.router)
api_router.include_router(detection.router)
api_router.include_router(grading.router)
api_router.include_router(models.router)
api_router.include_router(statistics.router)
api_router.include_router(export.router)
api_router.include_router(logs.router)