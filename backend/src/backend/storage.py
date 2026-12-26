"""文件存储抽象：本地目录（默认）与 MinIO/S3。"""

from __future__ import annotations

import io
import mimetypes
import os
import uuid
from datetime import datetime
from pathlib import Path

from backend.config import settings
from loguru import logger


class BaseStorage:
    name = "base"

    def save(self, data: bytes, filename: str) -> tuple[str, str]:
        """返回 (storage_path, url)。"""
        raise NotImplementedError

    def read(self, storage_path: str) -> bytes:
        raise NotImplementedError

    def delete(self, storage_path: str) -> None:
        raise NotImplementedError


class LocalStorage(BaseStorage):
    name = "local"

    def __init__(self, root: str) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _build_key(self, filename: str) -> str:
        ext = Path(filename).suffix.lower() or ".jpg"
        now = datetime.now()
        return f"{now:%Y}/{now:%m}/{now:%d}/{uuid.uuid4().hex}{ext}"

    def save(self, data: bytes, filename: str) -> tuple[str, str]:
        key = self._build_key(filename)
        target = self.root / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key, f"{settings.static_url_prefix}/{key}"

    def read(self, storage_path: str) -> bytes:
        return (self.root / storage_path).read_bytes()

    def delete(self, storage_path: str) -> None:
        try:
            (self.root / storage_path).unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("删除本地文件失败 {}: {}", storage_path, exc)


class MinioStorage(BaseStorage):
    name = "minio"

    def __init__(self) -> None:
        from minio import Minio  # 可选依赖

        self.client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        self.bucket = settings.minio_bucket
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)

    def _build_key(self, filename: str) -> str:
        ext = Path(filename).suffix.lower() or ".jpg"
        now = datetime.now()
        return f"{now:%Y}/{now:%m}/{now:%d}/{uuid.uuid4().hex}{ext}"

    def save(self, data: bytes, filename: str) -> tuple[str, str]:
        key = self._build_key(filename)
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        self.client.put_object(
            self.bucket, key, io.BytesIO(data), length=len(data), content_type=content_type
        )
        # 统一返回站内相对地址：由后端 /static/uploads/... 鉴权下载路由代理读取，
        # 不再返回无签名的桶内直链（桶非公开读时打不开，且会绕过站内鉴权）。
        return key, f"{settings.static_url_prefix}/{key}"

    def read(self, storage_path: str) -> bytes:
        response = self.client.get_object(self.bucket, storage_path)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def delete(self, storage_path: str) -> None:
        self.client.remove_object(self.bucket, storage_path)


_storage: BaseStorage | None = None


def get_storage() -> BaseStorage:
    global _storage
    if _storage is None:
        if settings.storage_backend.lower() == "minio":
            try:
                _storage = MinioStorage()
            except Exception as exc:
                logger.warning("MinIO 初始化失败，回退本地存储：{}", str(exc)[:160])
                _storage = LocalStorage(settings.local_storage_dir)
        else:
            _storage = LocalStorage(settings.local_storage_dir)
    return _storage


def read_image_bytes(storage_path: str) -> bytes:
    return get_storage().read(storage_path)