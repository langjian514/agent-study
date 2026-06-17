"""安全与权限管理模块"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import bcrypt
from jose import JWTError, jwt

from app.config import settings


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(
        plain_password.encode("utf-8"),
        hashed_password.encode("utf-8"),
    )


def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt(),
    ).decode("utf-8")


def create_access_token(
    data: dict[str, Any],
    expires_delta: Optional[timedelta] = None,
) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> Optional[dict[str, Any]]:
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        return None


# 权限常量
class Role(str):
    ADMIN = "admin"        # 系统管理员 - 完全控制
    DOC_ADMIN = "doc_admin"  # 文档管理员 - 文档CRUD
    USER = "user"          # 普通用户 - 仅问答
    VIEWER = "viewer"     # 访客 - 仅查看

    @classmethod
    def hierarchy(cls) -> dict[str, int]:
        return {
            cls.ADMIN: 100,
            cls.DOC_ADMIN: 50,
            cls.USER: 10,
            cls.VIEWER: 1,
        }

    @classmethod
    def has_permission(cls, user_role: str, required_role: str) -> bool:
        return cls.hierarchy().get(user_role, 0) >= cls.hierarchy().get(required_role, 0)
