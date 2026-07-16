from typing import Optional
from datetime import datetime
from sqlalchemy import String, Text, Integer, ForeignKey, JSON, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, SnowflakeMixin


class DocumentChunk(Base, SnowflakeMixin):
    __tablename__ = "document_chunks"

    document_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    kb_id: Mapped[str] = mapped_column(
        String(20), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chroma_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    meta_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    # 语义高亮预存句向量：[[start, end, [vec...]], ...]，按 start 升序。
    # 索引阶段切句 + embed 一次后持久化，查询高亮时只 embed query 一次 + 内存余弦，
    # 零句子 Ollama 调用（方案 B）。旧数据为空时自动回退实时 embed。
    sentence_embeddings: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(3), server_default=func.now(), nullable=False
    )
