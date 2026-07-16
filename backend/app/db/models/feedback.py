from typing import Optional
from sqlalchemy import String, Integer, Text, ForeignKey, JSON, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, SnowflakeMixin, TimestampMixin
import enum


class FeedbackRating(int, enum.Enum):
    terrible = 1
    poor = 2
    average = 3
    good = 4
    excellent = 5


class FeedbackCategory(str, enum.Enum):
    accuracy = "accuracy"           # 准确性
    relevance = "relevance"         # 相关性
    completeness = "completeness"   # 完整性
    clarity = "clarity"             # 清晰度
    other = "other"                 # 其他


class MessageFeedback(Base, SnowflakeMixin, TimestampMixin):
    """消息反馈模型 (Phase 4: 用户反馈收集)"""
    __tablename__ = "message_feedback"

    message_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[Optional[str]] = mapped_column(
        String(20), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    rating: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    category: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    meta_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)


class KnowledgeAnnotation(Base, SnowflakeMixin, TimestampMixin):
    """知识库标注模型 (Phase 4: 知识库测试与标注)"""
    __tablename__ = "knowledge_annotations"

    kb_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[Optional[str]] = mapped_column(
        String(20), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    question: Mapped[str] = mapped_column(String(1000), nullable=False)
    expected_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    actual_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retrieved_chunks: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    relevance_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 1-5
    is_approved: Mapped[Optional[bool]] = mapped_column(nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    meta_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
