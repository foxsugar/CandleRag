"""L3 操作审计日志模型"""
from typing import Optional

from sqlalchemy import String, Text

from app.db.models.base import Base, SnowflakeMixin, TimestampMixin
from sqlalchemy.orm import Mapped, mapped_column


class AuditLog(Base, SnowflakeMixin, TimestampMixin):
    """操作审计日志：记录关键写操作（上传/删除/分享/成员变更等）。

    设计为 best-effort：写入失败不影响主流程。
    """

    __tablename__ = "audit_logs"

    user_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    kb_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    target: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
