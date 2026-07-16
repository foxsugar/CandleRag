"""数据分析 API（Phase 3：从数据库查询真实数据 / Phase 4：完善反馈统计）"""
import logging

from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_user
from app.db.models.conversation import Conversation
from app.db.models.message import Message
from app.db.models.knowledge import KnowledgeBase
from app.db.models.document import Document
from app.db.models.feedback import MessageFeedback

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_user)])


@router.get("/overview")
async def analytics_overview(db: AsyncSession = Depends(get_db)):
    """总览统计"""
    # 对话总数
    result = await db.execute(select(func.count(Conversation.id)))
    total_conversations = result.scalar() or 0

    # 消息总数
    result = await db.execute(select(func.count(Message.id)))
    total_messages = result.scalar() or 0

    # 知识库数
    result = await db.execute(select(func.count(KnowledgeBase.id)))
    total_knowledge_bases = result.scalar() or 0

    # 文档总数
    result = await db.execute(select(func.count(Document.id)))
    total_documents = result.scalar() or 0

    # Token 总消耗
    result = await db.execute(
        select(func.coalesce(func.sum(Message.tokens_input + Message.tokens_output), 0))
    )
    total_tokens = result.scalar() or 0

    # ── Phase 4: 反馈总数 ──
    result = await db.execute(select(func.count(MessageFeedback.id)))
    total_feedback = result.scalar() or 0

    # 已索引文档数
    result = await db.execute(
        select(func.count(Document.id)).where(Document.status == "indexed")
    )
    indexed_docs = result.scalar() or 0

    logger.info(
        f"Analytics overview: {total_conversations} conversations, "
        f"{total_messages} messages, {total_knowledge_bases} KBs, "
        f"{total_documents} docs, {total_tokens} tokens, {total_feedback} feedback"
    )

    return {
        "total_conversations": total_conversations,
        "total_messages": total_messages,
        "total_knowledge_bases": total_knowledge_bases,
        "total_documents": total_documents,
        "total_tokens": total_tokens,
        "total_feedback": total_feedback,
        "indexed_documents": indexed_docs,
        "pending_documents": total_documents - indexed_docs,
    }


@router.get("/daily")
async def analytics_daily(db: AsyncSession = Depends(get_db)):
    """日趋势数据"""
    import datetime

    end_date = datetime.date.today()
    start_date = end_date - datetime.timedelta(days=13)

    daily_data = []
    for i in range(14):
        day = start_date + datetime.timedelta(days=i)
        day_start = datetime.datetime.combine(day, datetime.time.min)
        day_end = datetime.datetime.combine(day, datetime.time.max)

        # 当日对话数
        result = await db.execute(
            select(func.count(Conversation.id))
            .where(Conversation.created_at >= day_start)
            .where(Conversation.created_at <= day_end)
        )
        conv_count = result.scalar() or 0

        # 当日消息数
        result = await db.execute(
            select(func.count(Message.id))
            .where(Message.created_at >= day_start)
            .where(Message.created_at <= day_end)
        )
        msg_count = result.scalar() or 0

        # ── Phase 4: 当日反馈数 ──
        from app.db.models.feedback import MessageFeedback
        result = await db.execute(
            select(func.count(MessageFeedback.id))
            .where(MessageFeedback.created_at >= day_start)
            .where(MessageFeedback.created_at <= day_end)
        )
        feedback_count = result.scalar() or 0

        daily_data.append({
            "date": day.isoformat(),
            "conversations": conv_count,
            "messages": msg_count,
            "feedback": feedback_count,
        })

    return {"daily_data": daily_data}


@router.get("/models")
async def analytics_models(db: AsyncSession = Depends(get_db)):
    """模型使用分布"""
    from sqlalchemy import text

    result = await db.execute(
        select(Message.model_name, func.count(Message.id).label("count"))
        .where(Message.model_name.isnot(None))
        .group_by(Message.model_name)
        .order_by(text("count DESC"))
    )
    model_usage = [
        {"model": row[0], "count": row[1]}
        for row in result.all()
    ]

    return {"model_usage": model_usage}


@router.get("/feedback")
async def analytics_feedback(db: AsyncSession = Depends(get_db)):
    """用户反馈统计（Phase 4：从数据库查询真实数据）"""
    # 反馈总数
    result = await db.execute(select(func.count(MessageFeedback.id)))
    total_feedback = result.scalar() or 0

    # 平均评分
    result = await db.execute(select(func.avg(MessageFeedback.rating)))
    avg_rating = round(float(result.scalar() or 0.0), 2)

    # 评分分布
    result = await db.execute(
        select(MessageFeedback.rating, func.count(MessageFeedback.id))
        .group_by(MessageFeedback.rating)
        .order_by(MessageFeedback.rating)
    )
    rating_distribution = {str(row[0]): row[1] for row in result.all()}

    # 类别分布
    result = await db.execute(
        select(MessageFeedback.category, func.count(MessageFeedback.id))
        .where(MessageFeedback.category.isnot(None))
        .group_by(MessageFeedback.category)
        .order_by(func.count(MessageFeedback.id).desc())
    )
    category_distribution = {row[0]: row[1] for row in result.all() if row[0]}

    return {
        "total_feedback": total_feedback,
        "average_rating": avg_rating,
        "rating_distribution": rating_distribution,
        "category_distribution": category_distribution,
    }
