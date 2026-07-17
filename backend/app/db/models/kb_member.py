from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, SnowflakeMixin, TimestampMixin


class KBMember(Base, SnowflakeMixin, TimestampMixin):
    """知识库成员（P2-9 KB 协作 / 权限）"""

    __tablename__ = "kb_members"

    kb_id: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="viewer")
