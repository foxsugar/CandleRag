"""重排序模块（Phase 1 暂为占位，Phase 3 实现）"""
import logging
from typing import List

logger = logging.getLogger(__name__)


class Reranker:
    """文档重排序器

    Phase 1: 简单按分数排序
    Phase 3: 接入 Cross-Encoder 重排序
    """

    def rerank(self, query: str, documents: List[dict]) -> List[dict]:
        """重排序检索结果"""
        # Phase 1: 按 distance 升序排列（越小越相似）
        sorted_docs = sorted(documents, key=lambda x: x.get("distance", 1.0))
        return sorted_docs


_reranker: Reranker | None = None


def get_reranker() -> Reranker:
    global _reranker
    if _reranker is None:
        _reranker = Reranker()
    return _reranker
