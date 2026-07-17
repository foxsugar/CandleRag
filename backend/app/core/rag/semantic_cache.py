"""语义缓存（P2-6）：相同 / 近似问题复用「检索+生成」结果，降低延迟与 LLM 成本。

设计要点
--------
- 命中判定：用查询 embedding 与缓存条目的 embedding 计算余弦相似度，
  >= ``SEMANTIC_CACHE_SIMILARITY`` 视为命中（对措辞微调、同义改写鲁棒）。
- 存储后端：
  - 进程内 LRU（默认，零依赖，单进程开发足够）；
  - 可选 Redis（``SEMANTIC_CACHE_USE_REDIS=True`` 且 Redis 可达）：作为跨进程共享层，
    启动时预热、写入时双写、未命中时回源扫描（限制最近 N 条，避免全表扫描）。
- 任何异常均降级为「不命中」，绝不阻断主链路。
"""
import logging
import math
import time
from collections import OrderedDict
from typing import List, Optional

from app.config.settings import settings

logger = logging.getLogger(__name__)


def _cosine(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


class _MemoryCache:
    """进程内 LRU 缓存（按相似度命中）。"""

    def __init__(self, max_entries: int, ttl: int):
        self.max_entries = max_entries
        self.ttl = ttl
        self._store: "OrderedDict[str, dict]" = OrderedDict()

    def get(self, embedding: List[float]) -> Optional[dict]:
        now = time.time()
        best_key, best_score, best_val = None, -1.0, None
        expired = []
        for k, v in self._store.items():
            if now - v["ts"] > self.ttl:
                expired.append(k)
                continue
            score = _cosine(embedding, v["embedding"])
            if score > best_score:
                best_score, best_key, best_val = score, k, v
        for k in expired:
            self._store.pop(k, None)
        if best_key is not None and best_score >= settings.SEMANTIC_CACHE_SIMILARITY:
            # LRU 更新
            self._store.move_to_end(best_key)
            return {
                "answer": best_val["answer"],
                "citations": best_val["citations"],
                "score": round(best_score, 4),
                "source": "memory",
            }
        return None

    def put(self, embedding: List[float], answer: str, citations: list, metadata: dict) -> None:
        key = f"{time.time():.6f}_{id(embedding)}"
        self._store[key] = {
            "embedding": embedding,
            "answer": answer,
            "citations": citations,
            "metadata": metadata,
            "ts": time.time(),
        }
        self._store.move_to_end(key)
        while len(self._store) > self.max_entries:
            self._store.popitem(last=False)


class SemanticCache:
    """语义缓存门面：进程内 LRU + 可选 Redis 共享层。"""

    def __init__(self):
        self._mem = _MemoryCache(
            max_entries=settings.SEMANTIC_CACHE_MAX_ENTRIES,
            ttl=settings.SEMANTIC_CACHE_TTL,
        )
        self._redis = None
        self._redis_list_key = "rag:semantic_cache"
        self._redis_max_scan = 200
        if settings.SEMANTIC_CACHE_USE_REDIS:
            try:
                import redis.asyncio as aioredis

                self._redis = aioredis.from_url(
                    settings.REDIS_URL, encoding="utf-8", decode_responses=True
                )
                logger.info("Semantic cache Redis backend connected.")
            except Exception as e:
                logger.warning(f"Semantic cache Redis unavailable, in-memory only: {e}")
                self._redis = None

    async def get(self, embedding: List[float]) -> Optional[dict]:
        """命中返回 {answer, citations, score, source}，未命中返回 None。"""
        if not settings.SEMANTIC_CACHE_ENABLED or not embedding:
            return None
        try:
            hit = self._mem.get(embedding)
            if hit:
                return hit
            if self._redis is not None:
                return await self._redis_get(embedding)
        except Exception as e:
            logger.warning(f"Semantic cache get failed: {e}")
        return None

    async def put(
        self,
        embedding: List[float],
        answer: str,
        citations: list,
        metadata: Optional[dict] = None,
    ) -> None:
        if not settings.SEMANTIC_CACHE_ENABLED or not embedding:
            return
        try:
            self._mem.put(embedding, answer, citations, metadata or {})
            if self._redis is not None:
                await self._redis_put(embedding, answer, citations, metadata or {})
        except Exception as e:
            logger.warning(f"Semantic cache put failed: {e}")

    # ── Redis 共享层（扫描最近 N 条做相似度比对）──
    async def _redis_get(self, embedding: List[float]) -> Optional[dict]:
        try:
            entries = await self._redis.lrange(
                self._redis_list_key, 0, self._redis_max_scan - 1
            )
            import json

            best, best_score = None, -1.0
            for raw in entries:
                item = json.loads(raw)
                if time.time() - item.get("ts", 0) > settings.SEMANTIC_CACHE_TTL:
                    continue
                score = _cosine(embedding, item.get("embedding", []))
                if score > best_score:
                    best_score, best = score, item
            if best and best_score >= settings.SEMANTIC_CACHE_SIMILARITY:
                return {
                    "answer": best["answer"],
                    "citations": best.get("citations", []),
                    "score": round(best_score, 4),
                    "source": "redis",
                }
        except Exception as e:
            logger.warning(f"Redis cache get failed: {e}")
        return None

    async def _redis_put(self, embedding, answer, citations, metadata) -> None:
        try:
            import json

            item = {
                "embedding": embedding,
                "answer": answer,
                "citations": citations,
                "metadata": metadata,
                "ts": time.time(),
            }
            await self._redis.lpush(self._redis_list_key, json.dumps(item, ensure_ascii=False))
            await self._redis.ltrim(self._redis_list_key, 0, settings.SEMANTIC_CACHE_MAX_ENTRIES - 1)
            await self._redis.expire(self._redis_list_key, settings.SEMANTIC_CACHE_TTL * 2)
        except Exception as e:
            logger.warning(f"Redis cache put failed: {e}")


# 进程级单例
_cache: Optional[SemanticCache] = None


def get_semantic_cache() -> SemanticCache:
    global _cache
    if _cache is None:
        _cache = SemanticCache()
    return _cache
