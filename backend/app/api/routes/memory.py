"""用户记忆管理 API（查看 / 删除 / 清空），按当前用户隔离。"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_user
from app.db.models.user import User
from app.db.models.memory import UserMemory

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/")
async def list_memories(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_user),
):
    result = await db.execute(
        select(UserMemory)
        .where(UserMemory.user_id == current_user.id)
        .order_by(UserMemory.importance.desc(), UserMemory.created_at.desc())
    )
    items = result.scalars().all()
    return {
        "items": [
                           {
                    "id": m.id,
                    "mem_type": m.mem_type,
                    "mem_key": m.mem_key,
                    "content": m.content,
                "importance": m.importance,
                "source": m.source,
                "hit_count": m.hit_count,
                "created_at": m.created_at.isoformat() if m.created_at else None,
                "updated_at": m.updated_at.isoformat() if m.updated_at else None,
            }
            for m in items
        ],
        "total": len(items),
    }


@router.delete("/clear")
async def clear_memories(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """清空当前用户全部记忆"""
    await db.execute(delete(UserMemory).where(UserMemory.user_id == current_user.id))
    await db.commit()
    return {"message": "已清空"}


@router.delete("/{memory_id}")
async def delete_memory(
    memory_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_user),
):
    result = await db.execute(
        select(UserMemory).where(
            UserMemory.id == memory_id, UserMemory.user_id == current_user.id
        )
    )
    mem = result.scalar_one_or_none()
    if not mem:
        raise HTTPException(status_code=404, detail="记忆不存在")
    await db.delete(mem)
    await db.commit()
    return {"message": "已删除"}
