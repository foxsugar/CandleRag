"""Agent 配置/日志 API"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_user
from app.db.models.agent_config import AgentConfig
from app.schemas.chat import (
    AgentConfigCreate,
    AgentConfigUpdate,
    AgentConfigResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_user)])


# ========== Agent 配置 CRUD ==========

@router.get("/configs")
async def list_agent_configs(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """获取 Agent 配置列表"""
    result = await db.execute(
        select(AgentConfig)
        .order_by(AgentConfig.updated_at.desc())
        .offset(skip)
        .limit(limit)
    )
    configs = result.scalars().all()

    count_result = await db.execute(select(func.count(AgentConfig.id)))
    total = count_result.scalar() or 0

    return {
        "items": [
            {
                "id": c.id,
                "name": c.name,
                "description": c.description,
                "model_name": c.model_name,
                "temperature": float(c.temperature),
                "max_retries": c.max_retries,
                "tools": c.tools or [],
                "system_prompt": c.system_prompt,
                "is_active": c.is_active,
                "created_at": c.created_at.isoformat(),
                "updated_at": c.updated_at.isoformat(),
            }
            for c in configs
        ],
        "total": total,
    }


@router.post("/configs", status_code=201)
async def create_agent_config(
    data: AgentConfigCreate,
    db: AsyncSession = Depends(get_db),
):
    """创建 Agent 配置"""
    config = AgentConfig(
        name=data.name,
        description=data.description,
        model_name=data.model_name,
        temperature=data.temperature,
        max_retries=data.max_retries,
        tools=data.tools,
        system_prompt=data.system_prompt,
        is_active=True,
    )
    db.add(config)
    await db.commit()
    await db.refresh(config)

    return {
        "id": config.id,
        "name": config.name,
        "description": config.description,
        "model_name": config.model_name,
        "temperature": float(config.temperature),
        "max_retries": config.max_retries,
        "tools": config.tools or [],
        "system_prompt": config.system_prompt,
        "is_active": config.is_active,
        "created_at": config.created_at.isoformat(),
        "updated_at": config.updated_at.isoformat(),
    }


@router.get("/configs/{config_id}")
async def get_agent_config(
    config_id: str,
    db: AsyncSession = Depends(get_db),
):
    """获取 Agent 配置详情"""
    result = await db.execute(
        select(AgentConfig).where(AgentConfig.id == config_id)
    )
    config = result.scalar_one_or_none()
    if not config:
        raise HTTPException(status_code=404, detail="Agent 配置不存在")

    return {
        "id": config.id,
        "name": config.name,
        "description": config.description,
        "model_name": config.model_name,
        "temperature": float(config.temperature),
        "max_retries": config.max_retries,
        "tools": config.tools or [],
        "system_prompt": config.system_prompt,
        "is_active": config.is_active,
        "created_at": config.created_at.isoformat(),
        "updated_at": config.updated_at.isoformat(),
    }


@router.put("/configs/{config_id}")
async def update_agent_config(
    config_id: str,
    data: AgentConfigUpdate,
    db: AsyncSession = Depends(get_db),
):
    """更新 Agent 配置"""
    result = await db.execute(
        select(AgentConfig).where(AgentConfig.id == config_id)
    )
    config = result.scalar_one_or_none()
    if not config:
        raise HTTPException(status_code=404, detail="Agent 配置不存在")

    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(config, key, value)

    await db.commit()
    await db.refresh(config)

    return {
        "id": config.id,
        "name": config.name,
        "description": config.description,
        "model_name": config.model_name,
        "temperature": float(config.temperature),
        "max_retries": config.max_retries,
        "tools": config.tools or [],
        "system_prompt": config.system_prompt,
        "is_active": config.is_active,
        "created_at": config.created_at.isoformat(),
        "updated_at": config.updated_at.isoformat(),
    }


@router.delete("/configs/{config_id}")
async def delete_agent_config(
    config_id: str,
    db: AsyncSession = Depends(get_db),
):
    """删除 Agent 配置"""
    result = await db.execute(
        select(AgentConfig).where(AgentConfig.id == config_id)
    )
    config = result.scalar_one_or_none()
    if not config:
        raise HTTPException(status_code=404, detail="Agent 配置不存在")

    await db.delete(config)
    await db.commit()
    return {"message": "Agent 配置已删除"}


# ========== Agent 追踪 ==========

@router.get("/traces")
async def list_agent_traces(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Agent 执行追踪列表（从 Message 表查询包含 agent_trace 的记录）"""
    from app.db.models.message import Message, MessageRole

    result = await db.execute(
        select(Message)
        .where(
            Message.agent_trace.isnot(None),
            Message.role == MessageRole.assistant,
        )
        .order_by(Message.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    messages = result.scalars().all()

    count_result = await db.execute(
        select(func.count(Message.id)).where(
            Message.agent_trace.isnot(None),
            Message.role == MessageRole.assistant,
        )
    )
    total = count_result.scalar() or 0

    return {
        "items": [
            {
                "message_id": m.id,
                "conversation_id": m.conversation_id,
                "content_preview": (m.content or "")[:100],
                "agent_trace": m.agent_trace or [],
                "latency_ms": m.latency_ms,
                "model_name": m.model_name,
                "created_at": m.created_at.isoformat(),
            }
            for m in messages
        ],
        "total": total,
    }


@router.get("/traces/{message_id}")
async def get_agent_trace(
    message_id: str,
    db: AsyncSession = Depends(get_db),
):
    """追踪详情"""
    from app.db.models.message import Message

    result = await db.execute(
        select(Message).where(Message.id == message_id)
    )
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=404, detail="追踪记录不存在")

    return {
        "message_id": message.id,
        "conversation_id": message.conversation_id,
        "content": message.content,
        "agent_trace": message.agent_trace or [],
        "citations": message.citations or [],
        "tokens_input": message.tokens_input,
        "tokens_output": message.tokens_output,
        "latency_ms": message.latency_ms,
        "model_name": message.model_name,
        "created_at": message.created_at.isoformat(),
    }
