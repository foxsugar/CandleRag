"""用户反馈 API (Phase 4: 用户反馈收集)"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user, require_user
from app.db.models.feedback import MessageFeedback
from app.db.models.message import Message
from app.db.models.user import User
from app.schemas.auth import FeedbackCreate, FeedbackResponse, FeedbackStats

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_user)])


@router.post("/feedback", response_model=FeedbackResponse, status_code=201)
async def create_feedback(
    data: FeedbackCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User | None = Depends(get_current_user),
):
    """提交消息反馈"""
    # 验证消息存在
    result = await db.execute(select(Message).where(Message.id == data.message_id))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="消息不存在")

    feedback = MessageFeedback(
        message_id=data.message_id,
        user_id=current_user.id if current_user else None,
        rating=data.rating,
        category=data.category,
        comment=data.comment,
    )
    db.add(feedback)
    await db.commit()
    await db.refresh(feedback)

    logger.info(f"Feedback created: message={data.message_id}, rating={data.rating}")
    return FeedbackResponse(
        id=feedback.id,
        message_id=feedback.message_id,
        rating=feedback.rating,
        category=feedback.category,
        comment=feedback.comment,
        created_at=feedback.created_at.isoformat() if feedback.created_at else "",
    )


@router.get("/feedback/stats", response_model=FeedbackStats)
async def get_feedback_stats(db: AsyncSession = Depends(get_db)):
    """获取反馈统计"""
    # 总数
    result = await db.execute(select(func.count(MessageFeedback.id)))
    total = result.scalar() or 0

    # 平均评分
    result = await db.execute(select(func.avg(MessageFeedback.rating)))
    avg = result.scalar() or 0.0

    # 评分分布
    result = await db.execute(
        select(MessageFeedback.rating, func.count(MessageFeedback.id))
        .group_by(MessageFeedback.rating)
        .order_by(MessageFeedback.rating)
    )
    rating_dist = {str(row[0]): row[1] for row in result.all()}

    # 类别分布
    result = await db.execute(
        select(MessageFeedback.category, func.count(MessageFeedback.id))
        .where(MessageFeedback.category.isnot(None))
        .group_by(MessageFeedback.category)
        .order_by(func.count(MessageFeedback.id).desc())
    )
    cat_dist = {row[0]: row[1] for row in result.all() if row[0]}

    return FeedbackStats(
        total_feedback=total,
        average_rating=round(float(avg), 2),
        rating_distribution=rating_dist,
        category_distribution=cat_dist,
    )


@router.get("/feedback/message/{message_id}", response_model=list[FeedbackResponse])
async def get_message_feedback(
    message_id: str,
    db: AsyncSession = Depends(get_db),
):
    """获取消息的反馈列表"""
    result = await db.execute(
        select(MessageFeedback)
        .where(MessageFeedback.message_id == message_id)
        .order_by(MessageFeedback.created_at.desc())
    )
    feedbacks = result.scalars().all()
    return [
        FeedbackResponse(
            id=f.id, message_id=f.message_id, rating=f.rating,
            category=f.category, comment=f.comment,
            created_at=f.created_at.isoformat() if f.created_at else "",
        )
        for f in feedbacks
    ]
