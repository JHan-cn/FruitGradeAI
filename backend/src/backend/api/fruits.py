"""水果类别与品种接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import FruitCategory, FruitGradeRule, FruitInfo, User
from backend.schemas import CategoryOut, FruitCreate, FruitOut, FruitUpdate
from backend.security import get_current_user, require_roles
from shared.exceptions import BizError, NotFoundError
from shared.schemas import ok, page

router = APIRouter(prefix="/fruits", tags=["水果品种"])


@router.get("/categories", summary="类别列表")
def list_categories(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.scalars(select(FruitCategory).where(FruitCategory.status == 1).order_by(FruitCategory.sort)).all()
    return ok([CategoryOut.model_validate(r).model_dump() for r in rows])


@router.get("", summary="品种列表")
def list_fruits(
    page_no: int = Query(1, alias="page", ge=1),
    page_size: int = Query(50, ge=1, le=200),
    keyword: str | None = None,
    category_id: int | None = Query(None, description="按类别筛选，留空为全部类别"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    stmt = select(FruitInfo)
    if category_id:
        stmt = stmt.where(FruitInfo.category_id == category_id)
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where(FruitInfo.fruit_name.like(like) | FruitInfo.fruit_code.like(like))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(FruitInfo.id).offset((page_no - 1) * page_size).limit(page_size)).all()
    category_map = {c.id: c.category_name for c in db.scalars(select(FruitCategory)).all()}
    items = []
    for row in rows:
        item = FruitOut.model_validate(row).model_dump()
        item["category_name"] = category_map.get(row.category_id or -1)
        items.append(item)
    return ok(page(items, total, page_no, page_size))


@router.post("", summary="新增品种")
def create_fruit(
    payload: FruitCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    if db.scalar(select(FruitInfo).where(FruitInfo.fruit_code == payload.fruit_code)):
        raise BizError("品种编码已存在")
    fruit = FruitInfo(**payload.model_dump())
    db.add(fruit)
    db.flush()
    db.add(
        FruitGradeRule(
            fruit_id=fruit.id,
            rule_name=f"{fruit.fruit_name}默认分级规则",
            version="v1",
            weights={"appearance": 0.30, "size": 0.25, "maturity": 0.25, "defect": 0.20},
            thresholds=[
                {"grade": "特级", "min_score": 90},
                {"grade": "一级", "min_score": 80},
                {"grade": "二级", "min_score": 70},
                {"grade": "三级", "min_score": 0},
            ],
            size_range={"min": 65, "max": 95},
            is_default=1,
        )
    )
    db.commit()
    return ok(FruitOut.model_validate(fruit).model_dump(), "创建成功")


@router.put("/{fruit_id}", summary="更新品种")
def update_fruit(
    fruit_id: int,
    payload: FruitUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    fruit = db.get(FruitInfo, fruit_id)
    if fruit is None:
        raise NotFoundError("品种不存在")
    for field in ("fruit_name", "category_id", "aliases", "description", "status"):
        value = getattr(payload, field)
        if value is not None:
            setattr(fruit, field, value)
    db.commit()
    return ok(FruitOut.model_validate(fruit).model_dump(), "更新成功")


@router.delete("/{fruit_id}", summary="删除品种")
def delete_fruit(
    fruit_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    fruit = db.get(FruitInfo, fruit_id)
    if fruit is None:
        raise NotFoundError("品种不存在")
    db.delete(fruit)
    db.commit()
    return ok(None, "已删除")