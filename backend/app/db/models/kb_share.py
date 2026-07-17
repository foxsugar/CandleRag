from typing import Optional
from datetime import datetime

from sqlalchemy import String, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, SnowflakeMixin, TimestampMixin


class KBShare(Base, SnowflakeMixin, TimestampMixin):
    """知识库分享链接（P2-9 KB 协作 / 权限）

    permission: view（仅检索/对话）| edit（可上传文档、编辑设置）
    """

    __tablename__ = "kb_shares"

    kb_id: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    permission: Mapped[str] = mapped_column(String(20), nullable=False, default="view")
    created_by: Mapped[str] = mapped_column(String(20), nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(3), nullable=True)
