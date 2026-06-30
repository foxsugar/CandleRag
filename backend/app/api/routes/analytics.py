"""数据分析 API（Phase 1 占位）"""
import logging

from fastapi import APIRouter

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/overview")
async def analytics_overview():
    """总览统计（Phase 1 占位）"""
    return {
        "total_conversations": 0,
        "total_messages": 0,
        "total_knowledge_bases": 0,
        "total_documents": 0,
        "total_tokens": 0,
    }


@router.get("/daily")
async def analytics_daily():
    """日趋势数据（Phase 1 占位）"""
    return {"daily_data": []}


@router.get("/models")
async def analytics_models():
    """模型使用分布（Phase 1 占位）"""
    return {"model_usage": []}


@router.get("/feedback")
async def analytics_feedback():
    """用户反馈统计（Phase 1 占位）"""
    return {"total_feedback": 0, "average_rating": 0}
