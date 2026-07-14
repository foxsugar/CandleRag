"""GraphRAG 知识图谱 API（Phase 5: 高级演进）

提供：
- 为知识库构建/重建知识图谱（异步 Celery 任务）
- 查询图谱统计信息
- 图增强检索（返回向量 + 图遍历合并后的分片）
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.db.models.knowledge import KnowledgeBase
from app.core.graphrag.store import get_graph_store
from app.core.graphrag.retriever import graph_augmented_search
from app.config.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/{kb_id}/build")
async def build_graph(
    kb_id: str,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """为指定知识库构建知识图谱（异步任务）"""
    kb = (await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")

    from app.tasks.graphrag_task import build_knowledge_graph
    task = build_knowledge_graph.delay(kb_id, kb.chroma_collection)
    return {"message": "图谱构建任务已提交", "task_id": task.id, "collection": kb.chroma_collection}


@router.get("/{kb_id}/stats")
async def graph_stats(
    kb_id: str,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """查询知识库图谱统计（节点/边数量）"""
    kb = (await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")

    store = get_graph_store()
    if not store.exists(kb.chroma_collection):
        return {
            "kb_id": kb_id,
            "collection": kb.chroma_collection,
            "exists": False,
            "nodes": 0,
            "edges": 0,
        }
    graph = store.load(kb.chroma_collection)
    return {
        "kb_id": kb_id,
        "collection": kb.chroma_collection,
        "exists": True,
        "nodes": graph.number_of_nodes(),
        "edges": graph.number_of_edges(),
    }


@router.post("/{kb_id}/query")
async def graph_query(
    kb_id: str,
    payload: dict,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """图增强检索：向量 + 图谱遍历合并召回

    body: {"question": "...", "k": 10}
    """
    question = (payload or {}).get("question")
    k = int((payload or {}).get("k", 10))
    if not question:
        raise HTTPException(status_code=400, detail="缺少 question")

    kb = (await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")

    collection = kb.chroma_collection
    store = get_graph_store()
    if not store.exists(collection):
        raise HTTPException(status_code=400, detail="该知识库尚未构建图谱，请先调用 /build")

    from langchain_ollama import OllamaEmbeddings
    import asyncio
    try:
        embedding_fn = OllamaEmbeddings(model=settings.EMBEDDING_MODEL, base_url=settings.OLLAMA_BASE_URL)
        emb = await asyncio.to_thread(embedding_fn.embed_query, question)
        from app.db.vector_store import get_vector_store
        vs = get_vector_store()

        async def _vs(q, n):
            return await asyncio.to_thread(vs.similarity_search, collection, emb, k=n)

        docs = await graph_augmented_search(collection, question, _vs, k=k, model=settings.DEFAULT_MODEL)
    except Exception as e:
        logger.error(f"图增强检索失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"图增强检索失败：{str(e)}")

    return {
        "question": question,
        "count": len(docs),
        "documents": [
            {
                "id": d.get("id"),
                "content": (d.get("document") or d.get("content", ""))[:500],
                "score": round(1 - d.get("distance", 0), 4) if d.get("distance") else None,
                "graph_augmented": d.get("graph_augmented", False),
            }
            for d in docs
        ],
    }


@router.delete("/{kb_id}")
async def delete_graph(
    kb_id: str,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """删除知识库图谱"""
    kb = (await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")
    get_graph_store().delete(kb.chroma_collection)
    return {"message": "图谱已删除"}
