"""知识库业务逻辑"""
import logging
from typing import List, Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.snowflake import next_id_str
from app.db.models.knowledge import KnowledgeBase
from app.db.vector_store import VectorStoreManager
from app.schemas.knowledge import KnowledgeCreate, KnowledgeUpdate, ChunkStrategy

logger = logging.getLogger(__name__)


class KnowledgeService:
    def __init__(self, db: AsyncSession, vector_store: VectorStoreManager):
        self.db = db
        self.vector_store = vector_store

    async def create(self, data: KnowledgeCreate) -> KnowledgeBase:
        """创建知识库"""
        kb_id = next_id_str()
        chroma_collection = f"kb_{kb_id}"

        # 创建 Chroma collection
        chunk_strategy = data.chunk_strategy or ChunkStrategy()
        dimension = 1024  # 默认值，可根据 embedding_model 调整

        self.vector_store.get_or_create_collection(
            collection_name=chroma_collection,
            dimension=dimension,
        )

        # 创建数据库记录
        kb = KnowledgeBase(
            id=kb_id,
            name=data.name,
            description=data.description,
            embedding_model=data.embedding_model,
            chunk_strategy=chunk_strategy.model_dump() if data.chunk_strategy else None,
            chroma_collection=chroma_collection,
            vector_dimension=dimension,
        )
        self.db.add(kb)
        await self.db.commit()
        await self.db.refresh(kb)
        logger.info(f"Created knowledge base: {kb.name} (id={kb_id})")
        return kb

    async def get_list(
        self, skip: int = 0, limit: int = 20
    ) -> tuple[List[KnowledgeBase], int]:
        """获取知识库列表"""
        query = select(KnowledgeBase).order_by(KnowledgeBase.created_at.desc())
        count_query = select(func.count(KnowledgeBase.id))

        total_result = await self.db.execute(count_query)
        total = total_result.scalar() or 0

        result = await self.db.execute(query.offset(skip).limit(limit))
        items = list(result.scalars().all())
        return items, total

    async def get_by_id(self, kb_id: str) -> Optional[KnowledgeBase]:
        """根据 ID 获取知识库"""
        result = await self.db.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == kb_id)
        )
        return result.scalar_one_or_none()

    async def update(self, kb_id: str, data: KnowledgeUpdate) -> Optional[KnowledgeBase]:
        """更新知识库"""
        kb = await self.get_by_id(kb_id)
        if not kb:
            return None

        update_data = data.model_dump(exclude_unset=True)
        if "chunk_strategy" in update_data and update_data["chunk_strategy"] is not None:
            update_data["chunk_strategy"] = (
                data.chunk_strategy.model_dump()
                if hasattr(data.chunk_strategy, "model_dump")
                else data.chunk_strategy
            )

        for key, value in update_data.items():
            setattr(kb, key, value)

        await self.db.commit()
        await self.db.refresh(kb)
        logger.info(f"Updated knowledge base: {kb.name}")
        return kb

    async def delete(self, kb_id: str) -> bool:
        """删除知识库（含 Chroma 集合）"""
        kb = await self.get_by_id(kb_id)
        if not kb:
            return False

        # 删除 Chroma 集合
        self.vector_store.delete_collection(kb.chroma_collection)

        # 删除数据库记录
        await self.db.delete(kb)
        await self.db.commit()
        logger.info(f"Deleted knowledge base: {kb.name}")
        return True
