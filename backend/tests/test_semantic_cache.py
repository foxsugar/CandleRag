"""P2-6 语义缓存测试（不依赖 Redis / 外部服务）。"""
import asyncio

from app.core.rag import semantic_cache
from app.config.settings import settings


def test_cosine_similarity():
    assert semantic_cache._cosine([1.0, 0.0], [1.0, 0.0]) == 1.0
    assert semantic_cache._cosine([1.0, 0.0], [0.0, 1.0]) == 0.0
    assert semantic_cache._cosine([], []) == 0.0
    assert semantic_cache._cosine([1.0, 0.0], [2.0, 0.0]) == 1.0  # 同向归一化


async def test_memory_cache_hit_and_miss(monkeypatch):
    monkeypatch.setattr(settings, "SEMANTIC_CACHE_SIMILARITY", 0.95)
    monkeypatch.setattr(settings, "SEMANTIC_CACHE_USE_REDIS", False)

    cache = semantic_cache.SemanticCache()
    cache._redis = None  # 强制仅内存，避免触碰 Redis

    emb = [1.0, 0.0, 0.0]
    near = [0.99, 0.01, 0.0]   # 余弦 ~0.999，应命中
    far = [0.0, 1.0, 0.0]      # 余弦 0，应未命中

    await cache.put(emb, "答案是42", [{"chunk_id": "x"}], {})
    hit = await cache.get(near)
    assert hit is not None
    assert hit["answer"] == "答案是42"
    assert hit["source"] == "memory"

    miss = await cache.get(far)
    assert miss is None


async def test_cache_disabled(monkeypatch):
    monkeypatch.setattr(settings, "SEMANTIC_CACHE_ENABLED", False)
    monkeypatch.setattr(settings, "SEMANTIC_CACHE_USE_REDIS", False)
    cache = semantic_cache.SemanticCache()
    cache._redis = None
    await cache.put([1.0, 0.0], "x", [], {})
    assert await cache.get([1.0, 0.0]) is None  # 关闭后永远未命中
    monkeypatch.setattr(settings, "SEMANTIC_CACHE_ENABLED", True)


async def test_async_wrapper(monkeypatch):
    monkeypatch.setattr(settings, "SEMANTIC_CACHE_USE_REDIS", False)
    cache = semantic_cache.SemanticCache()
    cache._redis = None

    await cache.put([0.5, 0.5], "A", [], {})
    hit = await cache.get([0.5, 0.5])
    assert hit is not None and hit["answer"] == "A"
