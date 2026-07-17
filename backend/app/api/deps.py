"""依赖注入模块 (Phase 4: 添加用户认证相关依赖)"""
import logging
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import async_session
from app.db.vector_store import get_vector_store as _get_vector_store, VectorStoreManager
from app.db.models.user import User
from app.core.auth import decode_token

logger = logging.getLogger(__name__)

# HTTP Bearer token 安全方案
security = HTTPBearer(auto_error=False)


# ── 数据库 / 向量存储依赖 ──

async def get_db():
    """获取数据库会话"""
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()


def get_vector_store() -> VectorStoreManager:
    """获取向量存储管理器"""
    return _get_vector_store()


# ── 用户认证依赖 ──

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """获取当前登录用户（可选认证：未认证用户返回 None）"""
    if not credentials:
        return None
    payload = decode_token(credentials.credentials)
    if payload is None:
        return None
    user_id = payload.get("sub")
    if not user_id:
        return None
    result = await db.execute(select(User).where(User.id == user_id, User.is_active == True))
    return result.scalar_one_or_none()


async def require_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """要求用户必须已认证"""
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未提供认证令牌")
    payload = decode_token(credentials.credentials)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证令牌")
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证令牌")
    result = await db.execute(select(User).where(User.id == user_id, User.is_active == True))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在或已禁用")
    return user


async def require_superuser(current_user: User = Depends(require_user)) -> User:
    """要求超级管理员权限"""
    if not current_user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要管理员权限")
    return current_user


# ── P2-9 KB 协作 / 权限 ──
from app.services.kb_collaboration_service import KBCollaborationService


def require_kb_role(min_role: str = "viewer"):
    """依赖工厂：检查当前登录用户对指定知识库是否具备 >= min_role 的权限。

    用法：``Depends(require_kb_role("admin"))``。路径参数 ``kb_id`` 与查询参数
    ``share_token`` 由 FastAPI 自动注入。超级管理员始终放行；若该库无成员记录
    （legacy 公开库），已登录用户即视为有权。
    """

    async def checker(
        kb_id: str,
        share_token: Optional[str] = None,
        db: AsyncSession = Depends(get_db),
        user: User = Depends(require_user),
    ) -> User:
        svc = KBCollaborationService(db)
        ok = await svc.has_access(
            kb_id,
            user.id,
            min_role=min_role,
            share_token=share_token,
            superuser=user.is_superuser,
        )
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="无权访问该知识库"
            )
        return user

    return checker
