import logging
from typing import List, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config.settings import settings

logger = logging.getLogger(__name__)


class VectorStoreManager:
    """Chroma 向量存储管理器"""

    def __init__(self):
        if settings.CHROMA_USE_HTTP:
            self.client = chromadb.HttpClient(
                host=settings.CHROMA_HOST,
                port=settings.CHROMA_PORT,
            )
            logger.info(
                f"Connected to Chroma HTTP server at {settings.CHROMA_HOST}:{settings.CHROMA_PORT}"
            )
        else:
            self.client = chromadb.PersistentClient(
                path=settings.CHROMA_PERSIST_DIR,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            logger.info(f"Using Chroma persistent client at {settings.CHROMA_PERSIST_DIR}")

    def get_or_create_collection(self, collection_name: str, dimension: int = 1024):
        """获取或创建集合（每个知识库一个集合）"""
        return self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine", "dimension": dimension},
        )

    def add_documents(
        self,
        collection_name: str,
        ids: List[str],
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[dict],
    ):
        """向集合中添加文档向量"""
        collection = self.client.get_or_create_collection(collection_name)
        collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )
        logger.info(f"Added {len(ids)} documents to collection '{collection_name}'")

    def similarity_search(
        self,
        collection_name: str,
        query_embedding: List[float],
        k: int = 10,
        where: Optional[dict] = None,
    ) -> List[dict]:
        """相似度搜索"""
        collection = self.client.get_collection(collection_name)
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=k,
            where=where,
        )
        if not results["ids"]:
            return []

        items = []
        for i in range(len(results["ids"][0])):
            items.append(
                {
                    "id": results["ids"][0][i],
                    "document": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "distance": results["distances"][0][i] if results["distances"] else 0.0,
                }
            )
        return items

    def delete_documents(self, collection_name: str, ids: List[str]):
        """从集合中删除文档"""
        try:
            collection = self.client.get_collection(collection_name)
            collection.delete(ids=ids)
            logger.info(f"Deleted {len(ids)} documents from collection '{collection_name}'")
        except ValueError:
            logger.warning(f"Collection '{collection_name}' not found, skipping delete")

    def delete_collection(self, collection_name: str):
        """删除整个集合"""
        try:
            self.client.delete_collection(collection_name)
            logger.info(f"Deleted collection '{collection_name}'")
        except ValueError:
            logger.warning(f"Collection '{collection_name}' not found, skipping")

    def count(self, collection_name: str) -> int:
        """获取集合中文档数量"""
        try:
            collection = self.client.get_collection(collection_name)
            return collection.count()
        except ValueError:
            return 0


_vector_store: Optional[VectorStoreManager] = None


def get_vector_store() -> VectorStoreManager:
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStoreManager()
    return _vector_store
