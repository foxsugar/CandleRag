from typing import Optional
from sqlalchemy import String, Integer, Boolean, JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, SnowflakeMixin, TimestampMixin


class Conversation(Base, SnowflakeMixin, TimestampMixin):
    __tablename__ = "conversations"

    title: Mapped[str] = mapped_column(String(200), nullable=False, default="新对话")
    user_id: Mapped[Optional[str]] = mapped_column(
        String(20), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    kb_id: Mapped[Optional[str]] = mapped_column(
        String(20), ForeignKey("knowledge_bases.id", ondelete="SET NULL"), nullable=True
    )
    agent_config: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
