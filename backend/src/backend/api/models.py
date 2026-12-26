"""AI 模型管理接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import AiModel, User
from backend.schemas import ModelOut, ModelUpsert
from backend.security import get_current_user, require_roles
from shared.exceptions import NotFoundError
from shared.schemas import ok

router = APIRouter(prefix="/models", tags=["模型管理"])


@router.get("", summary="模型列表")
def list_models(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.scalars(select(AiModel).order_by(AiModel.model_type, AiModel.id)).all()
    return ok([ModelOut.model_validate(r).model_dump() for r in rows])


@router.post("", summary="新增模型记录")
def create_model(
    payload: ModelUpsert,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    model = AiModel(**payload.model_dump())
    db.add(model)
    db.commit()
    return ok(ModelOut.model_validate(model).model_dump(), "创建成功")


@router.put("/{model_id}", summary="更新模型")
def update_model(
    model_id: int,
    payload: ModelUpsert,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    model = db.get(AiModel, model_id)
    if model is None:
        raise NotFoundError("模型不存在")
    for field, value in payload.model_dump().items():
        setattr(model, field, value)
    db.commit()
    return ok(ModelOut.model_validate(model).model_dump(), "更新成功")


@router.delete("/{model_id}", summary="删除模型")
def delete_model(
    model_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    model = db.get(AiModel, model_id)
    if model is None:
        raise NotFoundError("模型不存在")
    db.delete(model)
    db.commit()
    return ok(None, "已删除")


@router.post("/{model_id}/activate", summary="启用模型（同类型仅保留一个启用）")
def activate_model(
    model_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    model = db.get(AiModel, model_id)
    if model is None:
        raise NotFoundError("模型不存在")
    db.query(AiModel).filter(AiModel.model_type == model.model_type).update({"is_active": 0})
    model.is_active = 1
    db.commit()
    return ok(ModelOut.model_validate(model).model_dump(), "已启用")