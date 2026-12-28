"""用户与角色接口（仅管理员可维护，管理员角色仅超级管理员可分配）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import OperationLog, Role, User, UserRole
from backend.schemas import ResetPasswordRequest, UserCreate, UserOut, UserUpdate
from backend.security import get_user_roles, hash_password, require_roles
from shared.exceptions import BizError, ForbiddenError, NotFoundError
from shared.schemas import ok, page

router = APIRouter(prefix="/users", tags=["用户管理"])

# 管理员级角色：只有超级管理员能分配或撤销，也只有超级管理员能改动这类账号
PRIVILEGED_ROLES = {"SUPER_ADMIN", "ADMIN"}


def _is_super_admin(db: Session, user: User) -> bool:
    return "SUPER_ADMIN" in get_user_roles(db, user.id)


def _validate_role_codes(db: Session, role_codes: list[str]) -> set[str]:
    codes = {code for code in (role_codes or []) if code}
    if not codes:
        raise BizError("至少需要为账号分配一个角色")
    known = {role.role_code for role in db.scalars(select(Role)).all()}
    invalid = sorted(codes - known)
    if invalid:
        raise BizError(f"无效的角色编码：{', '.join(invalid)}")
    return codes


def _assert_can_manage_target(db: Session, current: User, target_roles: set[str]) -> None:
    """ADMIN 不能改动超级管理员账号（含改资料、禁用、删除、改角色）。"""
    if "SUPER_ADMIN" in target_roles and not _is_super_admin(db, current):
        raise ForbiddenError("仅超级管理员可操作超级管理员账号")


def _assert_role_change_allowed(db: Session, current: User, target_roles: set[str], requested: set[str]) -> None:
    """非超级管理员不得授予或撤销 SUPER_ADMIN/ADMIN；角色未变时放行（便于编辑自身资料）。"""
    if _is_super_admin(db, current) or requested == target_roles:
        return
    if (target_roles | requested) & PRIVILEGED_ROLES:
        raise ForbiddenError("仅超级管理员可分配或撤销管理员角色")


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
    current: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    if db.scalar(select(User).where(User.username == payload.username)):
        raise BizError("用户名已存在")
    requested = _validate_role_codes(db, payload.role_codes)
    _assert_role_change_allowed(db, current, set(), requested)
    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        real_name=payload.real_name,
        email=payload.email,
        phone=payload.phone,
    )
    db.add(user)
    db.flush()
    _bind_roles(db, user.id, requested)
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
    target_roles = set(get_user_roles(db, user.id))
    _assert_can_manage_target(db, current, target_roles)
    for field in ("real_name", "email", "phone", "status"):
        value = getattr(payload, field)
        if value is not None:
            setattr(user, field, value)
    if payload.role_codes is not None:
        requested = _validate_role_codes(db, payload.role_codes)
        _assert_role_change_allowed(db, current, target_roles, requested)
        if user.id == current.id and "SUPER_ADMIN" in target_roles and "SUPER_ADMIN" not in requested:
            raise BizError("不能移除自己的超级管理员角色")
        db.query(UserRole).filter(UserRole.user_id == user.id).delete()
        _bind_roles(db, user.id, requested)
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
    target_roles = set(get_user_roles(db, user.id))
    _assert_can_manage_target(db, current, target_roles)
    if "SUPER_ADMIN" in target_roles:
        super_count = db.scalar(
            select(func.count())
            .select_from(UserRole)
            .join(Role, Role.id == UserRole.role_id)
            .where(Role.role_code == "SUPER_ADMIN")
        ) or 0
        if super_count <= 1:
            raise BizError("系统至少需要保留一个超级管理员")
    db.delete(user)
    db.commit()
    return ok(None, "已删除")


@router.post("/{user_id}/reset-password", summary="重置用户密码（管理员）")
def reset_user_password(
    user_id: int,
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
):
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("用户不存在")
    if user.id == current.id:
        raise BizError("修改自己的密码请使用「修改密码」功能")
    target_roles = set(get_user_roles(db, user.id))
    # ADMIN 不能操作超级管理员账号；且重置管理员（ADMIN/SUPER_ADMIN）密码仅超级管理员可做
    _assert_can_manage_target(db, current, target_roles)
    if target_roles & PRIVILEGED_ROLES and not _is_super_admin(db, current):
        raise ForbiddenError("仅超级管理员可重置管理员账号密码")

    user.password_hash = hash_password(payload.new_password)
    # 强制该用户下次使用前先改密
    user.must_change_password = 1
    # 审计日志：记录谁重置了哪个账号的密码（不记录密码内容）
    db.add(
        OperationLog(
            user_id=current.id,
            module="users",
            action="RESET_PASSWORD",
            method=request.method,
            path=request.url.path,
            ip=request.client.host if request.client else None,
            params={"target_user_id": user.id, "target_username": user.username},
            status_code=200,
        )
    )
    db.commit()
    return ok(None, "密码已重置，该用户下次登录后需先修改密码")


@router.get("/roles", summary="角色列表")
def list_roles(db: Session = Depends(get_db), _: User = Depends(require_roles("SUPER_ADMIN", "ADMIN"))):
    roles = db.scalars(select(Role).order_by(Role.id)).all()
    return ok([{"role_code": r.role_code, "role_name": r.role_name} for r in roles])


def _bind_roles(db: Session, user_id: int, role_codes: set[str]) -> None:
    for code in role_codes:
        role = db.scalar(select(Role).where(Role.role_code == code))
        if role:
            db.add(UserRole(user_id=user_id, role_id=role.id))