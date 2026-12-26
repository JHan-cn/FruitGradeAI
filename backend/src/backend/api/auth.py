"""认证接口：登录、登出、当前用户、修改密码。"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import User
from backend.schemas import ChangePasswordRequest, LoginRequest, UserBrief
from backend.security import (
    create_access_token,
    get_current_user,
    get_user_roles,
    hash_password,
    verify_password,
)
from shared.exceptions import BizError, ForbiddenError
from shared.schemas import ok

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/login", summary="账号密码登录")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == payload.username))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise BizError("用户名或密码错误", code=401, http_status=401)
    if user.status != 1:
        raise ForbiddenError("账号已被禁用，请联系管理员")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()

    token, expires_in = create_access_token(user.id, user.username)
    roles = get_user_roles(db, user.id)
    return ok(
        {
            "access_token": token,
            "token_type": "bearer",
            "expires_in": expires_in,
            "user": UserBrief.model_validate(user).model_dump(),
            "roles": roles,
        },
        "登录成功",
    )


@router.post("/logout", summary="登出（前端清除令牌）")
def logout(current: User = Depends(get_current_user)):
    return ok({"username": current.username}, "已登出")


@router.get("/me", summary="当前登录用户")
def me(current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    roles = get_user_roles(db, current.id)
    return ok(
        {
            "user": UserBrief.model_validate(current).model_dump(),
            "roles": roles,
            "permissions": sorted(_permissions_for(roles)),
        }
    )


@router.post("/change-password", summary="修改密码")
def change_password(
    payload: ChangePasswordRequest,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.old_password, current.password_hash):
        raise BizError("原密码不正确")
    current.password_hash = hash_password(payload.new_password)
    db.commit()
    return ok(None, "密码已修改")


_ROLE_PERMISSIONS = {
    "SUPER_ADMIN": {"*"},
    "ADMIN": {
        "dashboard:view",
        "fruit:manage",
        "rule:manage",
        "model:manage",
        "user:manage",
        "statistics:view",
        "detection:view",
        "detection:create",
    },
    "OPERATOR": {"dashboard:view", "detection:create", "detection:view"},
    "ANALYST": {"dashboard:view", "detection:view", "statistics:view"},
}


def _permissions_for(roles: list[str]) -> set[str]:
    perms: set[str] = set()
    for role in roles:
        perms |= _ROLE_PERMISSIONS.get(role, set())
    return perms