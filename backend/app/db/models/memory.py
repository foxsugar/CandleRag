"""用户长期记忆模型（User Memory）

存储从对话中抽取的用户事实与偏好，按 user_id 隔离，跨会话沉淀。
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import String, Text, Float, Integer, DateTime, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, SnowflakeMixin, TimestampMixin


class UserMemory(Base, SnowflakeMixin, TimestampMixin):
    __tablename__ = "user_memory"
    __table_args__ = (
        # 主题键去重：同类主题（如 name/occupation）在同一用户下唯一，新值覆盖旧值。
        # mem_key 为 NULL 时不参与唯一性（MySQL 允许多个 NULL），多条无 key 事实可共存。
        UniqueConstraint("user_id", "mem_type", "mem_key", name="uq_user_mem_key"),
    )

    user_id: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    mem_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    mem_key: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    importance: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="extracted")
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(3), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(3), nullable=True)
