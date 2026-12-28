"""图片上传与查询接口（支持文件上传与摄像头采集来源标记）。"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import DetectionResult, DetectionTask, ImageRecord, User
from backend.schemas import ImageOut
from backend.security import ensure_owner_or_admin, require_permission
from backend.services.storage_cleanup import delete_files_by_urls
from backend.storage import get_storage
from shared.constants import ALLOWED_IMAGE_EXT, ALLOWED_IMAGE_TYPES, MAX_IMAGE_SIZE_MB
from shared.exceptions import NotFoundError, ValidationError
from shared.schemas import ok, page

router = APIRouter(prefix="/images", tags=["图片管理"])

UPLOAD_CHUNK_SIZE = 1024 * 1024


def _check_file(name: str, content_type: str | None, size: int) -> None:
    suffix = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
    if suffix not in ALLOWED_IMAGE_EXT:
        raise ValidationError(f"不支持的图片格式：{suffix or name}，仅支持 JPG/PNG/WEBP")
    if content_type and content_type not in ALLOWED_IMAGE_TYPES and not content_type.startswith("application/octet"):
        raise ValidationError(f"不支持的 MIME 类型：{content_type}")
    if size > MAX_IMAGE_SIZE_MB * 1024 * 1024:
        raise ValidationError(f"图片超过 {MAX_IMAGE_SIZE_MB}MB 限制")


async def read_upload_limited(file: UploadFile) -> bytes:
    """分块读取上传内容，超过大小上限立即中止，避免把整文件一次性读进内存。"""
    limit = MAX_IMAGE_SIZE_MB * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise ValidationError(f"图片超过 {MAX_IMAGE_SIZE_MB}MB 限制")
        chunks.append(chunk)
    return b"".join(chunks)


def save_upload(
    db: Session,
    data: bytes,
    filename: str,
    content_type: str | None,
    source: str,
    user_id: int | None,
) -> tuple[ImageRecord, bool]:
    """落盘并写入 image_record；按 MD5 去重。返回 (记录, 是否重复)。"""
    _check_file(filename, content_type, len(data))
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValidationError("图片解码失败，文件可能已损坏")

    md5 = hashlib.md5(data).hexdigest()
    existing = db.scalar(select(ImageRecord).where(ImageRecord.md5 == md5).order_by(ImageRecord.id))
    if existing is not None:
        return existing, True

    height, width = image.shape[:2]
    storage = get_storage()
    storage_path, url = storage.save(data, filename)
    record = ImageRecord(
        image_no=f"IMG{datetime.now():%Y%m%d%H%M%S}{uuid.uuid4().hex[:6].upper()}",
        original_name=filename,
        storage_backend=storage.name,
        storage_path=storage_path,
        url=url,
        file_size=len(data),
        mime_type=content_type or "image/jpeg",
        width=width,
        height=height,
        md5=md5,
        source=source if source in {"upload", "camera"} else "upload",
        upload_user_id=user_id,
    )
    db.add(record)
    db.commit()
    return record, False


def _with_task_info(db: Session, record: ImageRecord) -> dict:
    item = ImageOut.model_validate(record).model_dump()
    task = db.scalar(
        select(DetectionTask).where(DetectionTask.image_id == record.id).order_by(DetectionTask.id.desc())
    )
    if task:
        item["latest_task_id"] = task.id
        item["latest_task_no"] = task.task_no
        item["latest_task_status"] = task.status
        results = db.scalars(select(DetectionResult).where(DetectionResult.task_id == task.id)).all()
        item["result_count"] = len(results)
        item["top_grade"] = results[0].grade if results else None
    else:
        item["result_count"] = 0
    return item


@router.post("/upload", summary="上传图片")
async def upload_image(
    file: UploadFile = File(...),
    source: str = Form("upload"),
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("detection:create")),
):
    data = await read_upload_limited(file)
    record, duplicate = save_upload(db, data, file.filename or "upload.jpg", file.content_type, source, current.id)
    return ok(
        {"image": ImageOut.model_validate(record).model_dump(), "duplicate": duplicate},
        "图片已存在，直接复用" if duplicate else "上传成功",
    )


@router.get("", summary="图片列表")
def list_images(
    page_no: int = Query(1, alias="page", ge=1),
    page_size: int = Query(12, ge=1, le=100),
    source: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("detection:view")),
):
    stmt = select(ImageRecord)
    if source:
        stmt = stmt.where(ImageRecord.source == source)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(ImageRecord.id.desc()).offset((page_no - 1) * page_size).limit(page_size)
    ).all()
    return ok(page([_with_task_info(db, row) for row in rows], total, page_no, page_size))


@router.get("/{image_id}", summary="图片详情")
def get_image(image_id: int, db: Session = Depends(get_db), _: User = Depends(require_permission("detection:view"))):
    record = db.get(ImageRecord, image_id)
    if record is None:
        raise NotFoundError("图片不存在")
    return ok(_with_task_info(db, record))


@router.delete("/{image_id}", summary="删除图片")
def delete_image(
    image_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("detection:create")),
):
    record = db.get(ImageRecord, image_id)
    if record is None:
        raise NotFoundError("图片不存在")
    # 只能删自己上传的图片；管理员可删任意图片
    ensure_owner_or_admin(db, current, record.upload_user_id, "图片")
    # 级联删除的任务不会自动删标注图，先把这些任务结果的标注图文件一并清理
    task_ids = db.scalars(select(DetectionTask.id).where(DetectionTask.image_id == record.id)).all()
    if task_ids:
        annotated_urls = db.scalars(
            select(DetectionResult.annotated_image_url).where(
                DetectionResult.task_id.in_(task_ids), DetectionResult.annotated_image_url.is_not(None)
            )
        ).all()
        if annotated_urls:
            delete_files_by_urls(annotated_urls)
    get_storage().delete(record.storage_path)
    db.delete(record)
    db.commit()
    return ok(None, "已删除")