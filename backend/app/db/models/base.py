from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.snowflake import next_id_str


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(3), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(3), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class SnowflakeMixin:
    id: Mapped[str] = mapped_column(
        String(20), primary_key=True, default=lambda: next_id_str()
    )
