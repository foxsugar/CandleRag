"""重排序模块（Phase 3：Cross-Encoder / 百炼重排序）

支持两种后端：
  - "bailian"：调用阿里云百炼（DashScope）text-rerank API，无需本地 GPU，
    复用 LITELLM_API_KEY（百炼密钥）与 BAILIAN_API_BASE 网关。
  - "local"：本地 sentence-transformers 的 CrossEncoder 模型（需 GPU/CPU 算力
    及模型下载）。
"""
import logging
from typing import List, Optional

import requests

from app.config.settings import settings

logger = logging.getLogger(__name__)


class Reranker:
    """文档重排序器"""

    def __init__(
        self,
        reranker_type: str = None,
        model_name: str = None,
    ):
        self.type = (reranker_type or settings.RERANKER_TYPE).lower()
        # 模型名：百炼用 RERANKER_MODEL，本地用 RERANKER_LOCAL_MODEL
        if model_name:
            self.model_name = model_name
        elif self.type == "local":
            self.model_name = settings.RERANKER_LOCAL_MODEL
        else:
            self.model_name = settings.RERANKER_MODEL
        self._model = None

    # ───────────────────────── 本地 CrossEncoder ─────────────────────────
    def _load_model(self):
        """延迟加载本地 Cross-Encoder 模型"""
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

    # ─────────────────────────── 公共入口 ───────────────────────────
    def rerank(
        self,
        query: str,
        documents: List[dict],
        top_k: Optional[int] = None,
    ) -> List[dict]:
        """对检索结果进行重排序

        Args:
            query: 原始查询
            documents: 检索到的文档列表，每项包含 content/document、metadata、score/distance
            top_k: 返回前 top_k 条结果，None 则返回全部

        Returns:
            重排序后的文档列表（相关性从高到低），每项额外包含 rerank_score
        """
        if not documents:
            return []

        if self.type == "bailian":
            return self._rerank_bailian(query, documents, top_k)
        return self._rerank_local(query, documents, top_k)

    # ─────────────────────────── 本地重排序 ───────────────────────────
    def _rerank_local(self, query, documents, top_k):
        self._load_model()

        # 如果没有 Cross-Encoder 模型，退化为按 distance 排序
        if self._model is None:
            return self._fallback_sort(documents, top_k)

        pairs = []
        for doc in documents:
            content = doc.get("content", doc.get("document", ""))
            pairs.append((query, content))

        try:
            scores = self._model.predict(pairs)
        except Exception as e:
            logger.error(f"Cross-Encoder predict failed: {e}")
            return self._fallback_sort(documents, top_k)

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

    # ─────────────────────────── 百炼重排序 ───────────────────────────
    def _rerank_bailian(self, query, documents, top_k):
        api_key = settings.BAILIAN_API_KEY or settings.LITELLM_API_KEY
        if not api_key:
            logger.warning("Bailian rerank enabled but no API key found; cascading to local reranker")
            return self._rerank_local_fallback(query, documents, top_k)

        url = f"{settings.BAILIAN_API_BASE.rstrip('/')}/api/v1/services/rerank/text-rerank/text-rerank"
        docs = [d.get("content", d.get("document", "")) for d in documents]
        payload = {
            "model": self.model_name,
            "input": {"query": query, "documents": docs},
            "parameters": {"top_n": len(documents)},
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            results = data["output"]["results"]  # 已按相关性降序，每项含 index / relevance_score
        except Exception as e:
            logger.error(f"Bailian rerank API failed: {e}; cascading to local reranker")
            return self._rerank_local_fallback(query, documents, top_k)

        scored_docs = []
        for r in results:
            idx = r["index"]
            if idx < 0 or idx >= len(documents):
                continue
            doc = documents[idx]
            doc["rerank_score"] = round(float(r.get("relevance_score", 0.0)), 4)
            scored_docs.append(doc)

        if top_k and top_k < len(scored_docs):
            scored_docs = scored_docs[:top_k]

        logger.info(
            f"Bailian reranked {len(documents)} docs -> top {len(scored_docs)}, "
            f"top score: {scored_docs[0]['rerank_score'] if scored_docs else 'N/A'}"
        )
        return scored_docs

    # ─────────────────────────── 级联兜底：本地重排序 ───────────────────────────
    def _rerank_local_fallback(self, query, documents, top_k):
        """百炼重排序不可用（无 key / API 失败）时，级联到本地 CrossEncoder。"""
        try:
            local = Reranker(reranker_type="local")
            return local.rerank(query, documents, top_k)
        except Exception as e:
            logger.warning(f"Local reranker fallback also failed: {e}")
            return self._fallback_sort(documents, top_k)

    # ─────────────────────────── 兜底排序 ───────────────────────────
    def _fallback_sort(self, documents, top_k):
        sorted_docs = sorted(documents, key=lambda x: x.get("distance", 1.0))
        for doc in sorted_docs:
            doc["rerank_score"] = round(1 - doc.get("distance", 0), 4)
        if top_k and top_k < len(sorted_docs):
            sorted_docs = sorted_docs[:top_k]
        return sorted_docs

    def rerank_with_scores(
        self,
        query: str,
        documents: List[dict],
        threshold: float = 0.0,
        top_k: Optional[int] = None,
    ) -> List[dict]:
        """重排序并过滤低分结果"""
        reranked = self.rerank(query, documents, top_k=None)
        filtered = [d for d in reranked if d.get("rerank_score", 0) >= threshold]
        if top_k and top_k < len(filtered):
            filtered = filtered[:top_k]
        return filtered


_reranker: Optional[Reranker] = None


def get_reranker(
    reranker_type: str = None,
    model_name: str = None,
) -> Reranker:
    global _reranker
    if _reranker is None:
        _reranker = Reranker(reranker_type=reranker_type, model_name=model_name)
    return _reranker
