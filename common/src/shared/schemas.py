"""共享响应模型：统一 {code, message, data} 结构与分页结构。"""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    code: int = 200
    message: str = "success"
    data: T | None = None


class PageData(BaseModel, Generic[T]):
    total: int = 0
    page: int = 1
    page_size: int = 10
    items: list[T] = Field(default_factory=list)


def ok(data=None, message: str = "success") -> dict:
    return {"code": 200, "message": message, "data": data}


def page(items: list, total: int, page_no: int, page_size: int) -> dict:
    return {
        "total": total,
        "page": page_no,
        "page_size": page_size,
        "items": items,
    }