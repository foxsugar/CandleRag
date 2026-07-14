"""GraphRAG 图增强检索（Phase 5: 高级演进）

将向量检索与知识图谱遍历结合：
1. 向量检索得到 top-k 分片；
2. 从问题中抽取实体，在图谱上做多跳遍历，召回与实体相关的更多分片；
3. 合并去重，优先保留图谱高关联度的分片。

当图谱不存在时自动退化为纯向量检索，保证可用性。
"""
import logging
from typing import Optional

from app.core.graphrag.builder import extract_query_entities
from app.core.graphrag.store import get_graph_store

logger = logging.getLogger(__name__)


async def graph_augmented_search(
    collection_name: str,
    query: str,
    vector_search_fn: callable,
    k: int = 10,
    graph_hops: int = 2,
    graph_top_k: int = 20,
    model: Optional[str] = None,
) -> list[dict]:
    """图增强检索

    Args:
        collection_name: Chroma 集合名
        query: 用户查询
        vector_search_fn: 同步/异步函数，签名 (query, k) -> list[dict]，返回含 "id" 的分片
        k: 最终返回的分片数
        graph_hops: 图遍历最大跳数
        graph_top_k: 图召回的最大分片数
        model: 实体抽取模型

    Returns:
        合并后的分片列表（已按相关度/关联度排序）
    """
    store = get_graph_store()
    if not store.exists(collection_name):
        logger.info("图谱不存在，退化为纯向量检索")
        return await _safe_call(vector_search_fn, query, k)

    graph = store.load(collection_name)

    # 1. 向量检索
    vector_docs = await _safe_call(vector_search_fn, query, k * 2)
    vector_ids = {d.get("id") for d in vector_docs}

    # 2. 实体抽取 + 图遍历
    entities = await extract_query_entities(query, model)
    graph_chunk_ids = []
    if entities:
        graph_chunk_ids = store.get_related_chunk_ids(
            graph, entities, max_hops=graph_hops, top_k=graph_top_k
        )

    # 3. 合并：优先向量命中，再用图谱补充
    merged = list(vector_docs)
    if graph_chunk_ids:
        # 需要从 Chroma 取这些分片内容
        extra = await _fetch_by_ids(collection_name, graph_chunk_ids, vector_ids)
        merged.extend(extra)

    # 截断到 k
    return merged[:k]


async def _safe_call(fn, query, k):
    import inspect
    if inspect.iscoroutinefunction(fn):
        return await fn(query, k)
    return fn(query, k)


async def _fetch_by_ids(collection_name: str, ids: list[str], exclude: set) -> list[dict]:
    """根据分片 ID 从 Chroma 取回分片内容"""
    if not ids:
        return []
    try:
        from app.db.vector_store import get_vector_store
        vs = get_vector_store()
        collection = vs.client.get_collection(collection_name)
        result = collection.get(ids=list(ids), include=["documents", "metadatas"])
        out = []
        for i, cid in enumerate(result.get("ids", [])):
            if cid in exclude:
                continue
            out.append({
                "id": cid,
                "document": (result.get("documents") or [])[i],
                "content": (result.get("documents") or [])[i],
                "metadata": (result.get("metadatas") or [{}])[i] or {},
                "distance": 0.0,
                "graph_augmented": True,
            })
        return out
    except Exception as e:
        logger.warning(f"图增强：按 ID 取回分片失败: {e}")
        return []
