"""重排序模块（Phase 3：接入 Cross-Encoder 重排序）"""
import logging
from typing import List, Optional

logger = logging.getLogger(__name__)


class Reranker:
    """文档重排序器

    Phase 3: 使用 Cross-Encoder 模型进行重排序，提升检索精度。
    支持 BAAI/bge-reranker-v2-m3 等 reranker 模型。
    """

    def __init__(self, model_name: str = "BAAI/bge-reranker-v2-m3"):
        self.model_name = model_name
        self._model = None

    def _load_model(self):
        """延迟加载 Cross-Encoder 模型"""
        if self._model is not None:
            return
        try:
            from sentence_transformers import CrossEncoder
            self._model = CrossEncoder(self.model_name)
            logger.info(f"Cross-Encoder model loaded: {self.model_name}")
        except ImportError:
            logger.warning(
                "sentence-transformers not installed. "
                "Install with: pip install sentence-transformers. "
                "Falling back to score-based sorting."
            )
            self._model = None
        except Exception as e:
            logger.warning(f"Failed to load Cross-Encoder model '{self.model_name}': {e}. Falling back.")
            self._model = None

    def rerank(
        self,
        query: str,
        documents: List[dict],
        top_k: Optional[int] = None,
    ) -> List[dict]:
        """使用 Cross-Encoder 对检索结果进行重排序

        Args:
            query: 原始查询
            documents: 检索到的文档列表，每项包含 content/document、metadata、score/distance
            top_k: 返回前 top_k 条结果，None 则返回全部

        Returns:
            重排序后的文档列表（相关性从高到低），每项额外包含 rerank_score
        """
        if not documents:
            return []

        self._load_model()

        # 如果没有 Cross-Encoder 模型，退化为按 distance 排序
        if self._model is None:
            sorted_docs = sorted(documents, key=lambda x: x.get("distance", 1.0))
            for i, doc in enumerate(sorted_docs):
                doc["rerank_score"] = round(1 - doc.get("distance", 0), 4)
            if top_k and top_k < len(sorted_docs):
                sorted_docs = sorted_docs[:top_k]
            return sorted_docs

        # 准备 Cross-Encoder 输入对
        pairs = []
        for doc in documents:
            content = doc.get("content", doc.get("document", ""))
            pairs.append((query, content))

        # 批量打分
        try:
            scores = self._model.predict(pairs)
        except Exception as e:
            logger.error(f"Cross-Encoder predict failed: {e}")
            sorted_docs = sorted(documents, key=lambda x: x.get("distance", 1.0))
            if top_k and top_k < len(sorted_docs):
                sorted_docs = sorted_docs[:top_k]
            return sorted_docs

        # 按分数降序排列
        scored_docs = []
        for doc, score in zip(documents, scores):
            doc["rerank_score"] = round(float(score), 4)
            scored_docs.append(doc)

        scored_docs.sort(key=lambda x: x["rerank_score"], reverse=True)

        if top_k and top_k < len(scored_docs):
            scored_docs = scored_docs[:top_k]

        logger.info(
            f"Reranked {len(documents)} docs -> top {len(scored_docs)}, "
            f"top score: {scored_docs[0]['rerank_score'] if scored_docs else 'N/A'}"
        )
        return scored_docs

    def rerank_with_scores(
        self,
        query: str,
        documents: List[dict],
        threshold: float = 0.0,
        top_k: Optional[int] = None,
    ) -> List[dict]:
        """重排序并过滤低分结果

        Args:
            query: 原始查询
            documents: 文档列表
            threshold: 分数阈值，低于此阈值的文档将被过滤
            top_k: 最多返回条数

        Returns:
            过滤并排序后的文档列表
        """
        reranked = self.rerank(query, documents, top_k=None)

        # 仅保留高于阈值的结果
        filtered = [d for d in reranked if d.get("rerank_score", 0) >= threshold]

        if top_k and top_k < len(filtered):
            filtered = filtered[:top_k]

        return filtered


_reranker: Optional[Reranker] = None


def get_reranker(model_name: str = "BAAI/bge-reranker-v2-m3") -> Reranker:
    global _reranker
    if _reranker is None:
        _reranker = Reranker(model_name=model_name)
    return _reranker
