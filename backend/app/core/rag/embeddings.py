"""统一的 bge-m3 embedding 客户端（进程级单例）。

项目多处需要 embedding（检索、GraphRAG、Agent、语义高亮、文档索引），
此前各自 `OllamaEmbeddings(...)` 实例化，既重复建连又无法共享。这里收敛为单例。

bge-m3 最佳实践：检索时 query 加前缀、document 不加前缀。
- embed_query(text)   : 带前缀，用于"问题"编码（检索 / 语义高亮的问题侧）
- embed_documents(lst): 不带前缀，用于"文档"编码（索引）
"""
import logging
from typing import List, Optional

from app.config.settings import settings

logger = logging.getLogger(__name__)

_EMBEDDING_FN: Optional[object] = None
_EMBEDDING_FAILED: bool = False

# bge-m3 官方推荐检索前缀（仅作用于 query）
_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


def get_embedding_fn():
    """返回进程级单例 OllamaEmbeddings（bge-m3）。不可用则返回 None 并标记。"""
    global _EMBEDDING_FN, _EMBEDDING_FAILED
    if _EMBEDDING_FAILED:
        return None
    if _EMBEDDING_FN is not None:
        return _EMBEDDING_FN
    try:
        from langchain_ollama import OllamaEmbeddings

        _EMBEDDING_FN = OllamaEmbeddings(
            model=settings.EMBEDDING_MODEL,
            base_url=settings.OLLAMA_BASE_URL,
        )
        logger.info(
            f"Embedding client loaded: {settings.EMBEDDING_MODEL} @ {settings.OLLAMA_BASE_URL}"
        )
    except Exception as e:
        logger.warning(f"Embedding client unavailable: {e}")
        _EMBEDDING_FAILED = True
        _EMBEDDING_FN = None
    return _EMBEDDING_FN


def embed_query(text: str) -> List[float]:
    """编码查询（带 bge-m3 检索前缀）。"""
    fn = get_embedding_fn()
    if fn is None:
        raise RuntimeError("Embedding client unavailable")
    return fn.embed_query(f"{_QUERY_PREFIX}{text}")


def embed_documents(texts: List[str]) -> List[List[float]]:
    """批量编码文档（不带前缀，符合 bge-m3 最佳实践）。"""
    fn = get_embedding_fn()
    if fn is None:
        raise RuntimeError("Embedding client unavailable")
    return fn.embed_documents(texts)
