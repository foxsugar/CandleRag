"""Chroma 检索器封装"""
import logging
from typing import List, Optional

from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from app.config.settings import settings

logger = logging.getLogger(__name__)


class ChromaRetriever:
    """基于 LangChain Chroma 封装的检索器"""

    def __init__(self, embedding_function: Embeddings):
        self.embedding_function = embedding_function

    def get_vector_store(self, collection_name: str) -> Chroma:
        return Chroma(
            collection_name=collection_name,
            embedding_function=self.embedding_function,
            persist_directory=settings.CHROMA_PERSIST_DIR,
            client_settings=settings.get_chroma_settings(),
        )

    def get_retriever(
        self,
        collection_name: str,
        k: int = 10,
        score_threshold: float = 0.0,
        search_type: str = "similarity",
        filter: Optional[dict] = None,
    ):
        vector_store = self.get_vector_store(collection_name)
        search_kwargs = {"k": k, "score_threshold": score_threshold}
        if filter:
            search_kwargs["filter"] = filter
        return vector_store.as_retriever(
            search_type=search_type,
            search_kwargs=search_kwargs,
        )

    def similarity_search(
        self,
        collection_name: str,
        query: str,
        k: int = 10,
        filter: Optional[dict] = None,
    ) -> List[dict]:
        """直接进行相似度搜索"""
        vector_store = self.get_vector_store(collection_name)
        results = vector_store.similarity_search_with_score(query, k=k, filter=filter)
        return [
            {
                "content": doc.page_content,
                "metadata": doc.metadata,
                "score": score,
                "id": doc.id,
            }
            for doc, score in results
        ]
