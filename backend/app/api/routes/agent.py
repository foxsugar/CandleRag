"""Agent 配置/日志 API（Phase 1 占位）"""
import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/configs")
async def list_agent_configs(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """获取 Agent 配置列表（Phase 1 返回空列表）"""
    # Phase 1: 暂不实现，返回空
    return {"items": [], "total": 0}


@router.post("/configs")
async def create_agent_config():
    """创建 Agent 配置（Phase 1 占位）"""
    raise HTTPException(status_code=501, detail="该功能将在 Phase 2 实现")


@router.get("/traces")
async def list_agent_traces():
    """Agent 执行追踪列表（Phase 1 占位）"""
    return {"items": [], "total": 0}


@router.get("/traces/{trace_id}")
async def get_agent_trace(trace_id: str):
    """追踪详情（Phase 1 占位）"""
    raise HTTPException(status_code=501, detail="该功能将在 Phase 2 实现")
