"""文档处理业务逻辑"""
import logging
import os
from typing import List, Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.snowflake import next_id_str
from app.db.models.document import Document, DocumentStatus
from app.db.models.document_chunk import DocumentChunk
from app.db.models.knowledge import KnowledgeBase
from app.db.vector_store import VectorStoreManager

logger = logging.getLogger(__name__)


class DocumentService:
    def __init__(self, db: AsyncSession, vector_store: VectorStoreManager):
        self.db = db
        self.vector_store = vector_store

    async def create_document(
        self,
        kb_id: str,
        filename: str,
        file_type: str,
        file_size: int,
        file_path: Optional[str] = None,
    ) -> Document:
        """创建文档记录"""
        doc = Document(
            id=next_id_str(),
            kb_id=kb_id,
            filename=filename,
            file_type=file_type,
            file_size=file_size,
            file_path=file_path,
            status=DocumentStatus.pending,
        )
        self.db.add(doc)
        await self.db.commit()
        await self.db.refresh(doc)
        logger.info(f"Created document record: {filename}")
        return doc

    async def get_documents_by_kb(
        self, kb_id: str, skip: int = 0, limit: int = 20
    ) -> tuple[List[Document], int]:
        """获取知识库下的文档列表"""
        query = (
            select(Document)
            .where(Document.kb_id == kb_id)
            .order_by(Document.created_at.desc())
        )
        count_query = select(func.count(Document.id)).where(Document.kb_id == kb_id)

        total_result = await self.db.execute(count_query)
        total = total_result.scalar() or 0

        result = await self.db.execute(query.offset(skip).limit(limit))
        items = list(result.scalars().all())
        return items, total

    async def get_by_id(self, doc_id: str) -> Optional[Document]:
        """根据 ID 获取文档"""
        result = await self.db.execute(
            select(Document).where(Document.id == doc_id)
        )
        return result.scalar_one_or_none()

    async def get_chunk_by_chroma_id(
        self, doc_id: str, chroma_id: str
    ) -> Optional["DocumentChunk"]:
        """根据文档 ID + 切片 chroma_id 获取完整切片记录（用于查看器加载完整片段）。"""
        result = await self.db.execute(
            select(DocumentChunk).where(
                DocumentChunk.document_id == doc_id,
                DocumentChunk.chroma_id == chroma_id,
            )
        )
        return result.scalar_one_or_none()

    async def delete_document(self, doc_id: str) -> bool:
        """删除文档（含 Chroma 向量和切片记录）"""
        doc = await self.get_by_id(doc_id)
        if not doc:
            return False

        # 获取知识库对应的 Chroma 集合名
        kb_result = await self.db.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == doc.kb_id)
        )
        kb = kb_result.scalar_one_or_none()

        if kb:
            # 获取所有切片的 chroma_id
            chunks_result = await self.db.execute(
                select(DocumentChunk).where(DocumentChunk.document_id == doc_id)
            )
            chunks = list(chunks_result.scalars().all())
            chroma_ids = [c.chroma_id for c in chunks if c.chroma_id]

            if chroma_ids:
                self.vector_store.delete_documents(kb.chroma_collection, chroma_ids)
                # 清理 parent-child 子块（仅存于 Chroma、不进 DB，避免孤儿）
                try:
                    coll = self.vector_store.client.get_collection(kb.chroma_collection)
                    child_res = coll.get(
                        where={"document_id": doc_id, "chunk_type": "child"},
                        include=[],
                    )
                    child_ids = child_res.get("ids") or []
                    if child_ids:
                        self.vector_store.delete_documents(kb.chroma_collection, child_ids)
                except Exception as _e:
                    logger.warning(f"Cleanup child chunks failed: {_e}")

        # 删除数据库记录（级联删除 document_chunks）
        await self.db.delete(doc)
        await self.db.commit()
        logger.info(f"Deleted document: {doc.filename}")
        return True

    async def update_status(
        self,
        doc_id: str,
        status: DocumentStatus,
        chunk_count: int = 0,
        error_message: Optional[str] = None,
    ) -> Optional[Document]:
        """更新文档状态"""
        doc = await self.get_by_id(doc_id)
        if not doc:
            return None
        doc.status = status
        doc.chunk_count = chunk_count
        if error_message:
            doc.error_message = error_message
        await self.db.commit()
        await self.db.refresh(doc)
        return doc

    async def save_chunks(
        self,
        doc_id: str,
        kb_id: str,
        chunks: List[dict],
    ) -> List[DocumentChunk]:
        """保存文档切片到数据库"""
        doc_chunks = []
        for i, chunk in enumerate(chunks):
            doc_chunk = DocumentChunk(
                id=next_id_str(),
                document_id=doc_id,
                kb_id=kb_id,
                chunk_index=i,
                content=chunk["content"],
                char_count=len(chunk["content"]),
                chroma_id=chunk.get("chroma_id"),
                meta_data=chunk.get("metadata", {}),
            )
            self.db.add(doc_chunk)
            doc_chunks.append(doc_chunk)

        await self.db.commit()
        for c in doc_chunks:
            await self.db.refresh(c)
        logger.info(f"Saved {len(chunks)} chunks for document {doc_id}")
        return doc_chunks
