"""密码哈希、JWT 令牌与鉴权依赖。"""

from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import settings
from backend.db import get_db
from backend.models import Role, User, UserRole
from shared.exceptions import ForbiddenError, UnauthorizedError

ALGORITHM = "HS256"
bearer_scheme = HTTPBearer(auto_error=False)

# 角色 -> 权限点：/auth/me 会返回给前端展示，接口层统一用 require_permission 校验
ROLE_PERMISSIONS: dict[str, set[str]] = {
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

# 已登出令牌黑名单：jti -> exp 时间戳。单进程内存实现，进程重启即清空；
# 多 worker / 多实例部署时应换成 Redis 或数据库表。
_revoked_lock = threading.Lock()
_revoked_jti: dict[str, float] = {}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(user_id: int, username: str) -> tuple[str, int]:
    expires_in = settings.access_token_expire_minutes * 60
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "username": username,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)
    return token, expires_in


def revoke_token(token: str) -> None:
    """把令牌加入黑名单（登出时调用），到期后自动清理。"""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return
    jti = payload.get("jti")
    if not jti:
        return
    exp = float(payload.get("exp") or 0)
    now = time.time()
    with _revoked_lock:
        for key in [k for k, v in _revoked_jti.items() if v <= now]:
            _revoked_jti.pop(key, None)
        _revoked_jti[str(jti)] = exp


def is_token_revoked(payload: dict) -> bool:
    jti = payload.get("jti")
    if not jti:
        return False
    with _revoked_lock:
        exp = _revoked_jti.get(str(jti))
        if exp is None:
            return False
        if exp <= time.time():
            _revoked_jti.pop(str(jti), None)
            return False
        return True


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("登录已过期，请重新登录") from exc
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("无效的登录凭证") from exc
    if is_token_revoked(payload):
        raise UnauthorizedError("登录状态已失效，请重新登录")
    return payload


def get_user_from_token(token: str, db: Session) -> User:
    """按令牌取用户（同时校验过期、登出黑名单、账号启用状态）。"""
    if not token:
        raise UnauthorizedError()
    payload = decode_token(token)
    user_id = payload.get("sub")
    user = db.get(User, int(user_id)) if user_id else None
    if user is None:
        raise UnauthorizedError("用户不存在")
    if user.status != 1:
        raise ForbiddenError("账号已被禁用")
    return user


# 被标记「必须先改密」的账号在改密前只放行这几个接口（自助改密页/页面初始化所需）
_MUST_CHANGE_ALLOWED_PATHS = ("/auth/me", "/auth/change-password", "/auth/logout")


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError()
    user = get_user_from_token(credentials.credentials, db)
    if getattr(user, "must_change_password", 0) and not request.url.path.endswith(
        _MUST_CHANGE_ALLOWED_PATHS
    ):
        raise ForbiddenError("请先修改密码（首次登录或密码被重置后需先设置新密码）")
    return user


def get_user_roles(db: Session, user_id: int) -> list[str]:
    rows = db.execute(
        select(Role.role_code).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)
    ).all()
    return [row[0] for row in rows]


def permissions_for_roles(roles: list[str]) -> set[str]:
    perms: set[str] = set()
    for role in roles:
        perms |= ROLE_PERMISSIONS.get(role, set())
    return perms


def require_roles(*role_codes: str):
    """角色校验依赖工厂：超级管理员默认放行。"""

    def _checker(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        roles = get_user_roles(db, user.id)
        if "SUPER_ADMIN" in roles:
            return user
        if not set(roles) & set(role_codes):
            raise ForbiddenError("当前角色无权执行该操作")
        return user

    return _checker


def require_permission(*permission_codes: str):
    """权限点校验依赖工厂：拥有其中任一权限点即放行，SUPER_ADMIN 默认放行。"""

    def _checker(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        roles = get_user_roles(db, user.id)
        if "SUPER_ADMIN" in roles:
            return user
        granted = permissions_for_roles(roles)
        if "*" in granted or granted & set(permission_codes):
            return user
        raise ForbiddenError("当前账号无权执行该操作")

    return _checker


def is_admin(db: Session, user: User) -> bool:
    roles = get_user_roles(db, user.id)
    return "SUPER_ADMIN" in roles or "ADMIN" in roles


def ensure_owner_or_admin(db: Session, current: User, owner_id: int | None, resource: str = "记录") -> None:
    """资源归属校验：仅本人或管理员可操作。"""
    if owner_id is not None and owner_id == current.id:
        return
    if is_admin(db, current):
        return
    raise ForbiddenError(f"无权操作他人的{resource}")