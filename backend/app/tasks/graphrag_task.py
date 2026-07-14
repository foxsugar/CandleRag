"""GraphRAG 图谱构建 Celery 任务（Phase 5: 高级演进）"""
import logging

from app.tasks.celery_app import celery_app
from app.core.graphrag.builder import build_graph_from_chunks
from app.core.graphrag.store import get_graph_store
from app.config.settings import settings

logger = logging.getLogger(__name__)


@celery_app.task(name="build_knowledge_graph")
def build_knowledge_graph(kb_id: str, collection_name: str):
    """从 Chroma 集合读取全部分片，构建知识图谱"""
    import asyncio
    from app.db.vector_store import get_vector_store

    vs = get_vector_store()
    try:
        collection = vs.client.get_collection(collection_name)
    except Exception as e:
        logger.error(f"图谱构建：集合不存在 {collection_name}: {e}")
        return {"error": f"集合不存在: {collection_name}"}

    # 分批读取（Chroma 单次 get 上限较大，这里直接全量）
    try:
        result = collection.get(include=["documents"], limit=10000)
    except Exception as e:
        logger.error(f"图谱构建：读取分片失败: {e}")
        return {"error": str(e)}

    ids = result.get("ids", [])
    docs = result.get("documents", [])
    chunks = [
        {"chunk_id": cid, "content": (doc or "")}
        for cid, doc in zip(ids, docs)
        if doc
    ]
    if not chunks:
        return {"error": "集合为空，无可构建分片"}

    logger.info(f"图谱构建：读取到 {len(chunks)} 个分片，开始抽取实体...")

    async def _run():
        return await build_graph_from_chunks(collection_name, chunks, model=settings.DEFAULT_MODEL)

    try:
        stats = asyncio.run(_run())
        logger.info(f"图谱构建完成: {stats}")
        return {"kb_id": kb_id, **stats}
    except Exception as e:
        logger.error(f"图谱构建失败: {e}", exc_info=True)
        return {"error": str(e)}
