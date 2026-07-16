from typing import Optional
from sqlalchemy import String, Text, Integer, Boolean, JSON, DECIMAL
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, SnowflakeMixin, TimestampMixin


class AgentConfig(Base, SnowflakeMixin, TimestampMixin):
    __tablename__ = "agent_configs"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False, default="gpt-4o-mini")
    temperature: Mapped[float] = mapped_column(
        DECIMAL(3, 2), nullable=False, default=0.7
    )
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    tools: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    system_prompt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
