"""认证接口：登录、登出、当前用户、修改密码。"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import User
from backend.schemas import ChangePasswordRequest, LoginRequest, UserBrief
from backend.security import (
    bearer_scheme,
    create_access_token,
    get_current_user,
    get_user_roles,
    hash_password,
    permissions_for_roles,
    revoke_token,
    verify_password,
)
from shared.exceptions import BizError, ForbiddenError
from shared.schemas import ok

router = APIRouter(prefix="/auth", tags=["认证"])

# 登录失败限流（进程内实现）：同一 IP + 用户名，5 分钟内失败 5 次后锁定 5 分钟。
# 多 worker / 多实例部署时应改成 Redis 计数。
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 300
LOGIN_LOCK_SECONDS = 300
_login_guard_lock = threading.Lock()
_login_failures: dict[str, list[float]] = {}
_login_locked_until: dict[str, float] = {}


def _login_key(request: Request, username: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{host}|{username.strip().lower()}"


def _ensure_login_not_locked(key: str) -> None:
    now = time.monotonic()
    with _login_guard_lock:
        deadline = _login_locked_until.get(key)
        if not deadline:
            return
        if deadline > now:
            wait = int(deadline - now) + 1
            raise BizError(f"登录失败次数过多，请 {wait} 秒后再试", code=429, http_status=429)
        _login_locked_until.pop(key, None)
        _login_failures.pop(key, None)


def _record_login_failure(key: str) -> None:
    now = time.monotonic()
    with _login_guard_lock:
        stamps = [t for t in _login_failures.get(key, []) if t > now - LOGIN_WINDOW_SECONDS]
        stamps.append(now)
        if len(stamps) >= LOGIN_MAX_FAILURES:
            _login_locked_until[key] = now + LOGIN_LOCK_SECONDS
            _login_failures.pop(key, None)
        else:
            _login_failures[key] = stamps


def _clear_login_failures(key: str) -> None:
    with _login_guard_lock:
        _login_failures.pop(key, None)
        _login_locked_until.pop(key, None)


@router.post("/login", summary="账号密码登录")
def login(request: Request, payload: LoginRequest, db: Session = Depends(get_db)):
    key = _login_key(request, payload.username)
    _ensure_login_not_locked(key)
    user = db.scalar(select(User).where(User.username == payload.username))
    if user is None or not verify_password(payload.password, user.password_hash):
        _record_login_failure(key)
        raise BizError("用户名或密码错误", code=401, http_status=401)
    if user.status != 1:
        raise ForbiddenError("账号已被禁用，请联系管理员")
    _clear_login_failures(key)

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


@router.post("/logout", summary="登出（吊销当前令牌）")
def logout(
    current: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    if credentials and credentials.credentials:
        revoke_token(credentials.credentials)
    return ok({"username": current.username}, "已登出")


@router.get("/me", summary="当前登录用户")
def me(current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    roles = get_user_roles(db, current.id)
    return ok(
        {
            "user": UserBrief.model_validate(current).model_dump(),
            "roles": roles,
            "permissions": sorted(permissions_for_roles(roles)),
        }
    )


@router.post("/change-password", summary="修改密码（自助）")
def change_password(
    payload: ChangePasswordRequest,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.old_password, current.password_hash):
        raise BizError("原密码不正确")
    if payload.new_password == payload.old_password:
        raise BizError("新密码不能与原密码相同")
    current.password_hash = hash_password(payload.new_password)
    # 清除“必须改密”标记（首次登录/管理员重置后的强制流程到此结束）
    current.must_change_password = 0
    db.commit()
    return ok(None, "密码已修改")