"""按 URL 清理存储中的派生文件（标注图等）。"""

from __future__ import annotations

from loguru import logger

from backend.config import settings
from backend.storage import get_storage


def storage_key_from_url(url: str | None) -> str | None:
    """把文件 URL 还原为存储 key。

    - 站内相对地址（/static/uploads/2026/12/26/xxx.jpg）→ 前缀之后的部分；
    - 兼容历史对象存储直链（http://host/<bucket>/<key>）。
    """
    if not url:
        return None
    prefix = settings.static_url_prefix.rstrip("/") + "/"
    if url.startswith(prefix):
        return url[len(prefix):].strip("/") or None
    if url.startswith(("http://", "https://")):
        marker = f"/{settings.minio_bucket}/"
        index = url.find(marker)
        if index >= 0:
            key = url[index + len(marker):].split("?")[0]
            return key or None
    return None


def delete_files_by_urls(urls) -> int:
    """删除 URL 对应的存储文件，返回处理条数；单个删除失败只记日志，不影响主流程。"""
    storage = get_storage()
    keys: list[str] = []
    seen: set[str] = set()
    for url in urls or []:
        key = storage_key_from_url(url)
        if key and key not in seen:
            seen.add(key)
            keys.append(key)
    deleted = 0
    for key in keys:
        try:
            storage.delete(key)
            deleted += 1
        except Exception as exc:
            logger.warning("清理存储文件失败 {}：{}", key, str(exc)[:160])
    return deleted