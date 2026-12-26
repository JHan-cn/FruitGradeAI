"""用户与角色接口（仅管理员可维护）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import Role, User, UserRole
from backend.schemas import UserCreate, UserOut, UserUpdate
from backend.security import get_current_user, get_user_roles, hash_password, require_roles
from shared.exceptions import BizError, NotFoundError
from shared.schemas import ok, page

router = APIRouter(prefix="/users", tags=["用户管理"])


@router.get("", summary="用户列表")
def list_users(
    page_no: int = Query(1, alias="page", ge=1),
    page_size: int = Query(10, ge=1, le=100),
    keyword: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    stmt = select(User)
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where(User.username.like(like) | User.real_name.like(like))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(User.id.desc()).offset((page_no - 1) * page_size).limit(page_size)).all()
    items = []
    for user in rows:
        item = UserOut.model_validate(user).model_dump()
        item["roles"] = get_user_roles(db, user.id)
        items.append(item)
    return ok(page(items, total, page_no, page_size))


@router.post("", summary="新增用户")
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    if db.scalar(select(User).where(User.username == payload.username)):
        raise BizError("用户名已存在")
    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        real_name=payload.real_name,
        email=payload.email,
        phone=payload.phone,
    )
    db.add(user)
    db.flush()
    _bind_roles(db, user.id, payload.role_codes)
    db.commit()
    return ok(UserOut.model_validate(user).model_dump(), "创建成功")


@router.put("/{user_id}", summary="更新用户")
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("用户不存在")
    for field in ("real_name", "email", "phone", "status"):
        value = getattr(payload, field)
        if value is not None:
            setattr(user, field, value)
    if payload.role_codes is not None:
        if user.id == current.id and "SUPER_ADMIN" not in payload.role_codes:
            raise BizError("不能移除自己的超级管理员角色")
        db.query(UserRole).filter(UserRole.user_id == user.id).delete()
        _bind_roles(db, user.id, payload.role_codes)
    db.commit()
    return ok(UserOut.model_validate(user).model_dump(), "更新成功")


@router.delete("/{user_id}", summary="删除用户")
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    if user_id == current.id:
        raise BizError("不能删除当前登录账号")
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("用户不存在")
    db.delete(user)
    db.commit()
    return ok(None, "已删除")


@router.get("/roles", summary="角色列表")
def list_roles(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    roles = db.scalars(select(Role).order_by(Role.id)).all()
    return ok([{"role_code": r.role_code, "role_name": r.role_name} for r in roles])


def _bind_roles(db: Session, user_id: int, role_codes: list[str]) -> None:
    for code in role_codes or []:
        role = db.scalar(select(Role).where(Role.role_code == code))
        if role:
            db.add(UserRole(user_id=user_id, role_id=role.id))